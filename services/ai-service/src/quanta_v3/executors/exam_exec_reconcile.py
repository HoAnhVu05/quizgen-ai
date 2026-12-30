# -*- coding: utf-8 -*-
"""Exam topic-to-book reconciliation and access verification."""
from __future__ import annotations
import asyncio, os, re, uuid
from typing import Any, Dict, List, Optional
from urllib.parse import quote
import httpx
try:
    from ...copilot_media import CHAT_EXPORTS_DIR, save_questions_docx_file, slugify_vietnamese_filename
except (ImportError, ValueError):
    try:
        from src.copilot_media import CHAT_EXPORTS_DIR, save_questions_docx_file, slugify_vietnamese_filename
    except ImportError:
        from copilot_media import CHAT_EXPORTS_DIR, save_questions_docx_file, slugify_vietnamese_filename
try:
    from ..dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                   fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                               fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
try:
    from ..error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
except (ImportError, ValueError):
    from src.quanta_v3.error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
from .common import (
    AI_DB, DOCS_DB, _clean_alpha_tokens, build_internal_headers, can_access_document, db_query,
    document_service_url, escape_like, exam_service_url, get_system_feature_flags, has_backing_store,
    http_get_json, http_json_with_status, http_post_json, match_text_score, norm_result,
    parse_bool_arg, parse_bounded_int, rag_service_url, resolve_verified_user_profile,
)
from .exam_helpers import (
    inspect_exam_async, inspect_exam_sync, list_exams_sync, load_saved_exam_questions_async,
    load_saved_exam_questions_sync, load_workspace_and_chat_questions_async,
    load_workspace_and_chat_questions_sync, normalize_questions_for_export, write_bytes_sync,
)

from .exam_exec_list import (_is_exam_http_get_patched, _normalize_exam_topic_query, _reconcile_book_against_topic_sync, _reconcile_book_with_rows, _text_matches_topic_tokens, _topic_present_in_book_content_sync)

_EE_FACADE_MOD = None

def _ee():
    if _EE_FACADE_MOD is not None:
        return _EE_FACADE_MOD
    from . import exam_exec as _m
    return _m


async def _reconcile_book_against_topic_async(
    book_id: str,
    book_name: str,
    topic_query: str,
    uid: str,
    email: str,
    ctx: Dict[str, Any],
    used_active_book: bool = True,
    explicit_other_book: bool = False,
    content_verified: bool = False,
    raw_topic_query: str = "",
) -> Dict[str, Any]:
    if not topic_query:
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    search_kw = raw_topic_query.strip() or topic_query
    accessible = await _ee()._fetch_accessible_docs_http(uid, email, ctx)
    if accessible is not None:
        active_row = next((r for r in accessible if str(r.get("id") or "").strip() == book_id), None)
        content_match = bool(content_verified)
        role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
        headers = build_internal_headers(uid, email, role, ctx)
        topic_norm = " ".join(_clean_alpha_tokens(topic_query))
        tokens = [t for t in topic_norm.split() if len(t) >= 2]
        if active_row and not content_match:
            active_hay = f"{active_row.get('name') or ''} {active_row.get('subject') or ''}"
            if match_text_score(topic_query, active_hay) < 0.45:
                ch_resp = await _ee().http_get_json(f"{document_service_url()}/documents/{quote(book_id, safe='')}/chapters", headers=headers, timeout=2.0)
                if isinstance(ch_resp, dict):
                    for ch in (ch_resp.get("chapters") or []):
                        if isinstance(ch, dict) and match_text_score(topic_norm, str(ch.get("title") or "")) >= 0.45:
                            content_match = True
                            break
                if not content_match:
                    search_modes = ("all_words", "any_token") if len(tokens) >= 2 else ("any_token",)
                    for search_mode in search_modes:
                        st_resp = await _ee().http_post_json(
                            f"{document_service_url()}/documents/internal/search-topic",
                            headers=headers,
                            json_body={"query": search_kw, "documentIds": [book_id], "matchMode": search_mode, "limit": 40},
                            timeout=2.5,
                        )
                        if isinstance(st_resp, dict):
                            chunks_m = st_resp.get("chunkMatches") or []
                            if any(
                                _text_matches_topic_tokens(f"{c.get('chapter') or ''} {c.get('textSnippet') or ''}", topic_norm, tokens)
                                for c in chunks_m if isinstance(c, dict)
                            ):
                                content_match = True
                                break
                if not content_match:
                    rag_resp = await _ee().http_post_json(
                        f"{rag_service_url()}/query-context",
                        headers=headers,
                        json_body={
                            "query": search_kw,
                            "documentIds": [book_id],
                            "top_k": 5,
                            "use_mmr": True,
                            "expand_context": False,
                        },
                        timeout=3.5,
                    )
                    if isinstance(rag_resp, dict):
                        rag_chunks = rag_resp.get("citationCards") or rag_resp.get("chunks") or []
                        for rc in rag_chunks:
                            if not isinstance(rc, dict):
                                continue
                            rc_did = str(rc.get("document_id") or rc.get("documentId") or "").strip()
                            if rc_did and rc_did != book_id:
                                continue
                            raw_rel = rc.get("relevanceScore")
                            raw_score = rc.get("score")
                            lex_score = float(rc.get("lexicalScore") or 0.0)
                            if (
                                (raw_rel is not None and float(raw_rel) >= 78.0)
                                or (raw_score is not None and float(raw_score) >= 0.78)
                                or (lex_score >= 65.0 and raw_rel is not None and float(raw_rel) >= 74.0)
                            ):
                                content_match = True
                                break
        res = _reconcile_book_with_rows(accessible, book_id, book_name, topic_query, content_match=content_match)
        if not res.get("ok") and res.get("error") == "NO_BOOK_MATCHING_TOPIC" and tokens:
            other_rows = {
                str(r.get("id") or "").strip(): r
                for r in accessible
                if str(r.get("id") or "").strip() and str(r.get("id") or "").strip() != book_id
            }
            if other_rows:
                st_all = await _ee().http_post_json(
                    f"{document_service_url()}/documents/internal/search-topic",
                    headers=headers,
                    json_body={"query": search_kw, "documentIds": list(other_rows.keys())[:80], "matchMode": "all_words" if len(tokens) >= 2 else "any_token", "returnAllChapters": False, "limit": 80},
                    timeout=3.0,
                )
                if isinstance(st_all, dict):
                    by_doc: Dict[str, List[str]] = {}
                    for ch in (st_all.get("chapterMatches") or st_all.get("chapters") or []):
                        if isinstance(ch, dict):
                            did = str(ch.get("document_id") or ch.get("documentId") or "").strip()
                            if did in other_rows:
                                by_doc.setdefault(did, []).append(str(ch.get("title") or ""))
                    for cm in (st_all.get("chunkMatches") or []):
                        if isinstance(cm, dict):
                            did = str(cm.get("document_id") or cm.get("documentId") or "").strip()
                            if did in other_rows:
                                by_doc.setdefault(did, []).append(f"{cm.get('chapter') or ''} {cm.get('textSnippet') or ''}")
                    hit_counts = st_all.get("chunkHitCounts") if isinstance(st_all.get("chunkHitCounts"), dict) else {}
                    matched_scores: List[tuple[int, str]] = []
                    for did, parts in by_doc.items():
                        item_hits = sum(1 for part in parts if _text_matches_topic_tokens(part, topic_norm, tokens))
                        if item_hits > 0:
                            matched_scores.append((max(item_hits, int(hit_counts.get(did) or 0)), did))
                    matched_scores.sort(key=lambda x: (-x[0], x[1]))
                    matched_ids = [did for _, did in matched_scores]
                    if len(matched_ids) == 1 or (
                        len(matched_scores) >= 2
                        and matched_scores[0][0] >= 5
                        and matched_scores[0][0] >= matched_scores[1][0] * 3
                    ):
                        best_id = matched_ids[0]
                        best = other_rows[best_id]
                        return {"ok": True, "bookId": best_id, "bookName": str(best.get("name") or ""), "switchedFromActive": True}
                    if len(matched_ids) >= 2:
                        return {"ok": False, "error": "AMBIGUOUS_BOOK_FOR_TOPIC", "candidates": [{"id": did, "name": other_rows[did].get("name")} for did in matched_ids[:5]]}
        return res
    return await asyncio.to_thread(
        _reconcile_book_against_topic_sync,
        book_id,
        book_name,
        topic_query,
        uid,
        email,
        used_active_book=used_active_book,
        explicit_other_book=explicit_other_book,
    )


def _verify_accessible_book_sync(
    book_id: str,
    book_name: str,
    uid: str,
    email: str,
) -> Dict[str, Any]:
    """Fallback kiểm tra giáo trình mục tiêu trong `DOCS_DB` nếu HTTP offline và fallback được bật."""
    if not _ee().is_cross_db_fallback_allowed() or not _ee().has_backing_store(DOCS_DB):
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    rows = fallback_list_documents(
        columns="id, user_id, name, is_shared",
        limit=200,
        db_query_fn=_ee().db_query,
    )
    accessible = [r for r in rows if can_access_document(r, uid, email)]
    if book_id:
        match_id = next((r for r in accessible if str(r.get("id") or "").strip() == book_id), None)
        if not match_id:
            return {"ok": False, "error": f"DOCUMENT_NOT_FOUND:{book_id}"}
        return {"ok": True, "bookId": str(match_id.get("id") or book_id), "bookName": str(match_id.get("name") or "").strip() or book_name}
    if book_name:
        scored = [
            (-match_text_score(book_name, str(r.get("name") or "")), i, r)
            for i, r in enumerate(accessible)
            if match_text_score(book_name, str(r.get("name") or "")) > 0.0
        ]
        scored.sort(key=lambda x: (x[0], x[1]))
        if not scored:
            return {"ok": False, "error": f"DOCUMENT_NOT_FOUND:{book_name}"}
        best = scored[0][2]
        return {"ok": True, "bookId": str(best.get("id") or ""), "bookName": str(best.get("name") or book_name)}
    return {"ok": True, "bookId": book_id, "bookName": book_name}


async def _verify_accessible_book_async(
    book_id: str,
    book_name: str,
    uid: str,
    email: str,
    ctx: Dict[str, Any],
) -> Dict[str, Any]:
    accessible = await _ee()._fetch_accessible_docs_http(uid, email, ctx)
    if accessible is not None:
        if book_id:
            match_id = next((r for r in accessible if str(r.get("id") or "").strip() == book_id), None)
            if not match_id:
                return {"ok": False, "error": f"DOCUMENT_NOT_FOUND:{book_id}"}
            return {"ok": True, "bookId": str(match_id.get("id") or book_id), "bookName": str(match_id.get("name") or "").strip() or book_name}
        if book_name:
            scored = [
                (
                    -match_text_score(book_name, str(r.get("name") or "")),
                    0 if bool(r.get("isActiveVersion", r.get("is_active_version", True))) else 1,
                    -int(r.get("versionNumber") or r.get("version_number") or 1),
                    i,
                    r,
                )
                for i, r in enumerate(accessible)
                if match_text_score(book_name, str(r.get("name") or "")) > 0.0
            ]
            scored.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
            if not scored:
                return {"ok": False, "error": f"DOCUMENT_NOT_FOUND:{book_name}"}
            best = scored[0][4]
            return {"ok": True, "bookId": str(best.get("id") or ""), "bookName": str(best.get("name") or book_name)}
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    return await asyncio.to_thread(_ee()._verify_accessible_book_sync, book_id, book_name, uid, email)


_MSG_BOOK_REF_RE = re.compile(
    r"(?:từ|theo|của|trong|về|dựa\s+trên|dựa\s+vào)?\s*"
    r"(?:giáo\s*trình|tài\s*liệu|sách|cuốn|môn|học\s*phần|file|tệp)\s+"
    r"([^\n\r,.?!;]{2,80})",
    re.IGNORECASE,
)
_MSG_BOOK_TAIL_RE = re.compile(
    r"\s+(?:cho\s+(?:tôi|mình|em|anh|chị|thầy|cô)|giúp\s+(?:tôi|mình|em|anh|chị)|"
    r"nhé|nha|đi|ạ|với|gồm|khoảng|có\s+\d+|\d+\s+câu).*$",
    re.IGNORECASE,
)


def infer_requested_book_topic(user_message: str, active_book_name: str) -> str:
    """Extract an explicitly requested textbook/subject phrase from user_message if it differs from active_book_name."""
    raw = str(user_message or "").strip()
    if not raw:
        return ""
    for m in _MSG_BOOK_REF_RE.finditer(raw):
        cand = _MSG_BOOK_TAIL_RE.sub("", m.group(1).strip()).strip(" '\"`:-")
        norm = _normalize_exam_topic_query(cand)
        if not norm:
            continue
        if not active_book_name or match_text_score(norm, active_book_name) < 0.45:
            return norm
    return ""
