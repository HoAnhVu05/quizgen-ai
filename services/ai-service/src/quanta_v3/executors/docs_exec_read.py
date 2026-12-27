# -*- coding: utf-8 -*-
"""Document readPages executor and page/chapter sync helpers."""
from __future__ import annotations
import asyncio, math, os, re, unicodedata
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote
try:
    from ...copilot_system_rag import async_query_system_knowledge
    from .ui_whitelist import sanitize_ui_leaks
except (ImportError, ValueError):
    try:
        from src.copilot_system_rag import async_query_system_knowledge
        from src.quanta_v3.ui_whitelist import sanitize_ui_leaks
    except ImportError:
        from copilot_system_rag import async_query_system_knowledge
        from quanta_v3.ui_whitelist import sanitize_ui_leaks
try:
    from ..dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                   fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                               fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
from .common import (
    DOCS_DB, _GENERIC_TITLE_FILLERS, _clean_alpha_tokens, _expand_owner_alias_keys,
    build_internal_headers, can_access_document, db_query, document_service_url, escape_like,
    has_backing_store, http_get_json, http_json_with_status, http_post_json, match_text_score,
    norm_result, parse_bool_arg, parse_bounded_int, rag_service_url, strip_accents, tokenize,
)

from .docs_exec_list import _is_docs_http_get_patched, _is_docs_http_post_patched

_DE_FACADE_MOD = None

def _de():
    if _DE_FACADE_MOD is not None:
        return _DE_FACADE_MOD
    from . import docs_exec as _m
    return _m


from .docs_exec_list import _extract_docs_list, _fetch_docs_sync


def _read_doc_meta_and_chapters_sync(doc_id: str) -> Dict[str, Any]:
    if not _de().is_cross_db_fallback_allowed():
        return {"doc": None, "chapters": []}
    doc_rows = fallback_get_documents_by_ids(
        [doc_id],
        columns="id, user_id, name, is_shared",
        db_query_fn=_de().db_query,
        require_store=False,
    )
    chapters = fallback_doc_chapters(doc_id=doc_id, db_query_fn=_de().db_query, require_store=False)
    return {"doc": doc_rows[0] if doc_rows else None, "chapters": chapters}


def _read_doc_pages_sync(doc_id: str, start_page: int, end_page: int, chap_q: str) -> List[Dict[str, Any]]:
    if not _de().is_cross_db_fallback_allowed():
        return []
    if chap_q:
        return fallback_query_doc_chunks(
            "SELECT page_number, chapter, text_snippet FROM document_chunks "
            "WHERE document_id = ? AND LOWER(chapter) LIKE ? ESCAPE '!' ORDER BY page_number ASC LIMIT 8",
            (doc_id, f"%{escape_like(chap_q.lower())}%"),
            db_query_fn=_de().db_query,
        )
    return fallback_query_doc_chunks(
        "SELECT page_number, chapter, text_snippet FROM document_chunks "
        "WHERE document_id = ? AND page_number BETWEEN ? AND ? ORDER BY page_number ASC LIMIT 10",
        (doc_id, start_page, end_page),
        db_query_fn=_de().db_query,
    )


async def exec_doc_read_pages(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    doc_id = str(args.get("document_id") or args.get("documentId") or ctx.get("documentId") or "").strip()
    if not doc_id:
        return norm_result(False, error="MISSING_DOCUMENT_ID", extra={"hint": "Chưa xác định được mã giáo trình cần thao tác. Thầy/Cô vui lòng chọn giáo trình cụ thể từ thư viện trước ạ."})

    headers = build_internal_headers(uid, email, role, ctx)
    chapters_url = f"{document_service_url()}/documents/{quote(doc_id, safe='')}/chapters"
    http_meta: Any = None
    if _is_docs_http_get_patched():
        http_meta = await _de().http_get_json(chapters_url, headers=headers, timeout=2.5)
    else:
        meta_res = await _de().http_json_with_status("GET", chapters_url, headers=headers, timeout=2.5)
        if meta_res.get("ok"):
            http_meta = meta_res.get("data")
        elif not _de().is_cross_db_fallback_allowed():
            sc = int(meta_res.get("status_code") or 0)
            if sc == 404:
                return norm_result(False, item_id=doc_id, error=f"DOCUMENT_NOT_FOUND:{doc_id}")
            if sc == 403:
                return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")
            return norm_result(False, item_id=doc_id, error=str(meta_res.get("error") or "SERVICE_UNAVAILABLE"))
    if isinstance(http_meta, dict) and http_meta.get("documentId"):
        doc_row = {
            "id": http_meta.get("documentId") or doc_id,
            "user_id": http_meta.get("userId") or "",
            "name": http_meta.get("documentName") or "Giáo trình",
            "is_shared": bool(http_meta.get("isShared")),
        }
        raw_chaps = http_meta.get("chapters") if isinstance(http_meta.get("chapters"), list) else []
        norm_chaps = [
            {
                "chapter_index": ch.get("chapter_index") if "chapter_index" in ch else ch.get("chapterIndex", idx),
                "title": ch.get("title") or "",
                "page_start": ch.get("page_start") if "page_start" in ch else ch.get("pageStart"),
                "page_end": ch.get("page_end") if "page_end" in ch else ch.get("pageEnd"),
            }
            for idx, ch in enumerate(raw_chaps)
            if isinstance(ch, dict)
        ]
        used_http_meta = True
    else:
        meta = await asyncio.to_thread(_read_doc_meta_and_chapters_sync, doc_id)
        doc_row = meta.get("doc")
        norm_chaps = meta.get("chapters") or []
        used_http_meta = False

    if not doc_row:
        return norm_result(False, item_id=doc_id, error=f"DOCUMENT_NOT_FOUND:{doc_id}")
    if not can_access_document(doc_row, uid, email):
        return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")

    doc_name = str(doc_row.get("name") or "Giáo trình")
    chapters_items = norm_chaps if args.get("include_chapters", True) else []

    pages_items: List[Dict[str, Any]] = []
    if args.get("start_page") is not None or args.get("end_page") is not None or not chapters_items:
        raw_start = args.get("start_page") if args.get("start_page") is not None else args.get("page_start")
        raw_end = args.get("end_page") if args.get("end_page") is not None else args.get("page_end")
        p_start, start_ok = parse_bounded_int(raw_start, 1, min_val=1, max_val=10000)
        if not start_ok or p_start is None:
            return norm_result(False, item_id=doc_id, error="INVALID_PAGE_RANGE")
        p_end, end_ok = parse_bounded_int(raw_end, p_start + 3, min_val=1, max_val=10000)
        if not end_ok or p_end is None or (raw_end is not None and p_end < p_start):
            return norm_result(False, item_id=doc_id, error="INVALID_PAGE_RANGE")
        p_end = min(p_start + 5, max(p_start, p_end))
        chap_q = str(args.get("chapter_query") or "").strip()

        chunk_params: Dict[str, Any] = {"chapter": chap_q, "limit": 8} if chap_q else {
            "page_start": p_start, "page_end": p_end, "limit": 10
        }
        http_chunks = await _de().http_get_json(
            f"{document_service_url()}/documents/{quote(doc_id, safe='')}/chunks",
            headers=headers,
            params=chunk_params,
            timeout=2.5,
        )
        if isinstance(http_chunks, dict) and isinstance(http_chunks.get("chunks"), list):
            pages_items = [
                {
                    "page_number": c.get("pageNumber") if "pageNumber" in c else c.get("page_number"),
                    "chapter": c.get("chapter") or "",
                    "text_snippet": c.get("textSnippet") or c.get("text") or c.get("text_snippet") or "",
                }
                for c in http_chunks["chunks"]
                if isinstance(c, dict)
            ]
        elif not used_http_meta or _de().is_cross_db_fallback_allowed():
            pages_items = await asyncio.to_thread(_read_doc_pages_sync, doc_id, p_start, p_end, chap_q)

    rag_sources = [
        {"documentName": doc_name, "pageNumber": p.get("page_number"), "chapter": p.get("chapter") or ""}
        for p in pages_items[:5]
    ]
    merged_items = pages_items if pages_items else chapters_items
    return norm_result(
        True,
        item_id=doc_id,
        items=merged_items,
        rag_sources=rag_sources,
        extra={"document_name": doc_name, "chapters": chapters_items, "pages": pages_items},
    )
