# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Documents & RAG Executor (`executors/docs_exec.py`):
- `doc.list`: liệt kê/lọc giáo trình từ `document-service` HTTP hoặc `DOCS_DB` qua `db_compat`.
- `doc.readPages`: đọc mục lục chương và nội dung trang giáo trình.
- `doc.searchRag`: tra cứu ngữ nghĩa `rag-service /query-context` (kèm fallback `DOCS_DB` chunks)
  hoặc tri thức hệ thống Closed-World (`scope='system'`).
"""

from __future__ import annotations

import asyncio
import math
import os
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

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

import re
from urllib.parse import quote

try:
    from ..dev_db_fallback import (
        fallback_doc_chapters,
        fallback_get_documents_by_ids,
        fallback_list_documents,
        fallback_query_doc_chunks,
        is_cross_db_fallback_allowed,
    )
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (
        fallback_doc_chapters,
        fallback_get_documents_by_ids,
        fallback_list_documents,
        fallback_query_doc_chunks,
        is_cross_db_fallback_allowed,
    )

from .common import (
    DOCS_DB,
    _GENERIC_TITLE_FILLERS,
    _clean_alpha_tokens,
    _expand_owner_alias_keys,
    build_internal_headers,
    can_access_document,
    db_query,
    document_service_url,
    escape_like,
    has_backing_store,
    http_get_json,
    http_json_with_status,
    http_post_json,
    match_text_score,
    norm_result,
    parse_bool_arg,
    parse_bounded_int,
    rag_service_url,
    strip_accents,
    tokenize,
)


def _topic_lexical_grounding(keyword: str, hay_text: str) -> Tuple[bool, float, int]:
    """Đo mức độ bám từ khóa chủ đề (không dấu, loại bỏ từ đệm chung) trên văn bản tài liệu."""
    all_toks = [t for t in _clean_alpha_tokens(keyword) if len(t) >= 2]
    kw_toks = [t for t in all_toks if t not in _GENERIC_TITLE_FILLERS] or all_toks
    if not kw_toks:
        return False, 0.0, 0
    kw_norm = " ".join(kw_toks)
    hay_norm = " ".join(_clean_alpha_tokens(hay_text))
    if not hay_norm:
        return False, 0.0, len(kw_toks)
    phrase_hit = bool(re.search(rf"(?:^| ){re.escape(kw_norm)}(?:$| )", hay_norm))
    hay_set = set(hay_norm.split())
    matched = sum(1 for t in kw_toks if t in hay_set)
    return phrase_hit, matched / max(1, len(kw_toks)), len(kw_toks)


def _fetch_docs_sync() -> List[Dict[str, Any]]:
    return fallback_list_documents(
        columns="id, user_id, name, total_pages, chapters_count, status, progress, is_shared, author_name",
        db_query_fn=db_query,
    )


def _extract_docs_list(payload: Any) -> Optional[List[Dict[str, Any]]]:
    if isinstance(payload, dict) and isinstance(payload.get("documents"), list):
        return [r for r in payload["documents"] if isinstance(r, dict)]
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    return None


_orig_docs_http_get = http_get_json
_orig_docs_http_post = http_post_json


def _is_docs_http_get_patched() -> bool:
    return http_get_json is not _orig_docs_http_get


def _is_docs_http_post_patched() -> bool:
    return http_post_json is not _orig_docs_http_post


async def exec_doc_list(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    scope = str(args.get("scope") or "documents").strip().lower()
    headers = build_internal_headers(uid, email, role, ctx)
    if scope != "documents":
        valid_scopes = ("progress", "preflight", "versions", "dashboard_summary", "upload_guard")
        if scope not in valid_scopes:
            return norm_result(False, error=f"UNSUPPORTED_DOC_LIST_SCOPE:{scope}")
        base = document_service_url()
        if scope == "dashboard_summary":
            qparams = {"user_id": uid} if uid and uid != "guest-copilot" else None
            res = await http_json_with_status("GET", f"{base}/documents/dashboard/summary", headers=headers, params=qparams, timeout=3.0)
            if not res.get("ok") or not isinstance(res.get("data"), dict):
                return norm_result(False, error=str(res.get("error") or "DOC_DASHBOARD_SUMMARY_FAILED"))
            d = res["data"]
            inner = d.get("data") if isinstance(d.get("data"), dict) else d
            return norm_result(True, items=inner.get("sharedDocuments") or [], extra={"summary": inner, **d})
        if scope == "upload_guard":
            res = await http_json_with_status("GET", f"{base}/documents/upload-guard-status", headers=headers, timeout=3.0)
            if not res.get("ok") or not isinstance(res.get("data"), dict):
                return norm_result(False, error=str(res.get("error") or "UPLOAD_GUARD_STATUS_FAILED"))
            return norm_result(True, items=[res["data"]], extra={"uploadGuard": res["data"], **res["data"]})
        doc_id = str(args.get("document_id") or args.get("documentId") or args.get("bookId") or "").strip()
        if not doc_id:
            return norm_result(False, error="MISSING_DOCUMENT_ID")
        ep_map = {
            "progress": (f"/documents/{quote(doc_id, safe='')}/progress", None),
            "preflight": (f"/documents/{quote(doc_id, safe='')}/preflight", {"chapters": str(args["chapters"]).strip()} if args.get("chapters") else None),
            "versions": (f"/documents/{quote(doc_id, safe='')}/versions", None),
        }
        ep, qparams = ep_map[scope]
        res = await http_json_with_status("GET", f"{base}{ep}", headers=headers, params=qparams, timeout=3.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=doc_id, error=str(res.get("error") or f"DOC_{scope.upper()}_FAILED"))
        d = res["data"]
        items = d.get("versions") if scope == "versions" and isinstance(d.get("versions"), list) else [d]
        return norm_result(True, item_id=doc_id, items=items, extra={scope: d, **d})

    include_shared = bool(args.get("include_shared", True))
    keyword = str(args.get("keyword") or "").strip()
    lim, lim_ok = parse_bounded_int(args.get("limit"), 40, min_val=1, max_val=50)
    if not lim_ok or lim is None:
        return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải là số nguyên từ 1 đến 50."})
    offset, off_ok = parse_bounded_int(args.get("offset"), 0, min_val=0, max_val=500)
    if not off_ok or offset is None:
        return norm_result(False, error="INVALID_OFFSET", extra={"hint": "Tham số offset phải là số nguyên >= 0."})

    my_url = f"{document_service_url()}/documents"
    docs_http_err = ""
    if _is_docs_http_get_patched():
        if include_shared:
            remote_my_raw, remote_shared_raw = await asyncio.gather(
                http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "true"}, timeout=2.5),
                http_get_json(my_url, headers=headers, params={"scope": "shared", "limit": 250, "group_by_lineage": "true"}, timeout=2.5),
            )
        else:
            remote_my_raw = await http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "true"}, timeout=2.5)
            remote_shared_raw = None
    else:
        if include_shared:
            r_my, r_sh = await asyncio.gather(
                http_json_with_status("GET", my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "true"}, timeout=2.5),
                http_json_with_status("GET", my_url, headers=headers, params={"scope": "shared", "limit": 250, "group_by_lineage": "true"}, timeout=2.5),
            )
            remote_my_raw = r_my.get("data") if r_my.get("ok") else None
            remote_shared_raw = r_sh.get("data") if r_sh.get("ok") else None
            if not r_my.get("ok") and not r_sh.get("ok"):
                docs_http_err = str(r_my.get("error") or r_sh.get("error") or "SERVICE_UNAVAILABLE")
        else:
            r_my = await http_json_with_status("GET", my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "true"}, timeout=2.5)
            remote_my_raw = r_my.get("data") if r_my.get("ok") else None
            remote_shared_raw = None
            if not r_my.get("ok"):
                docs_http_err = str(r_my.get("error") or "SERVICE_UNAVAILABLE")

    my_rows = _extract_docs_list(remote_my_raw)
    shared_rows = _extract_docs_list(remote_shared_raw) if include_shared else []
    used_http = my_rows is not None or (include_shared and shared_rows is not None)

    raw_rows: List[Dict[str, Any]] = []
    if used_http:
        seen_ids = set()
        for bucket in (my_rows or [], shared_rows or []):
            for row in bucket:
                rid = str(row.get("id") or "").strip()
                if rid and rid in seen_ids:
                    continue
                if rid:
                    seen_ids.add(rid)
                raw_rows.append(row)
    elif is_cross_db_fallback_allowed():
        raw_rows = await asyncio.to_thread(_fetch_docs_sync)
    else:
        return norm_result(False, error=docs_http_err or "SERVICE_UNAVAILABLE")

    total_own = 0
    total_shared = 0
    scored_matches: List[tuple] = []
    accessible_catalog: List[Dict[str, Any]] = []
    accessible_by_id: Dict[str, Dict[str, Any]] = {}
    owner_keys = {k for k in (uid.lower(), email) if k and k != "guest-copilot"}

    for idx, r in enumerate(raw_rows):
        row_uid = str(r.get("user_id") or r.get("userId") or "").strip().lower()
        is_owner = bool(row_uid and row_uid in owner_keys)
        is_shared = bool(r.get("is_shared") if "is_shared" in r else r.get("isShared"))
        if not used_http and not is_owner and not (include_shared and is_shared):
            continue
        if not include_shared and is_shared and not is_owner:
            continue

        if is_owner:
            total_own += 1
        elif is_shared:
            total_shared += 1

        name = str(r.get("name") or "")
        ver_num = int(r.get("versionNumber") or r.get("version_number") or 1)
        doc_entry = {
            "id": str(r.get("id") or ""),
            "name": name,
            "totalPages": int(r.get("total_pages") or r.get("totalPages") or 0),
            "chaptersCount": int(r.get("chapters_count") or r.get("chaptersCount") or 0),
            "status": str(r.get("status") or ""),
            "isShared": is_shared,
            "authorName": r.get("author_name") or r.get("authorName"),
            "lineageId": str(r.get("lineageId") or r.get("lineage_id") or r.get("id") or ""),
            "versionNumber": ver_num,
            "versionCount": int(r.get("versionCount") or r.get("version_count") or 1),
            "isActiveVersion": bool(r.get("isActiveVersion") if "isActiveVersion" in r else r.get("is_active_version", True)),
            "pendingVersion": r.get("pendingVersion") or r.get("pending_version"),
        }
        if doc_entry["id"]:
            accessible_by_id[doc_entry["id"]] = doc_entry
        if len(accessible_catalog) < 25:
            accessible_catalog.append(doc_entry)

        score = match_text_score(keyword, name) if keyword else 1.0
        if keyword and score <= 0.0:
            continue
        scored_matches.append((-score, 0 if is_owner else 1, idx, doc_entry))

    scored_matches.sort(key=lambda item: (item[0], item[1], item[2]))
    filtered = [item[3] for item in scored_matches]
    match_source = "title"

    # Nếu lọc theo tên trả 0 kết quả nhưng kho có sách -> HTTP-first search-topic + RAG ngữ nghĩa
    if keyword and not filtered and accessible_by_id:
        match_source = "topic_rag"
        topic_hits: Dict[str, Dict[str, Any]] = {}
        accessible_doc_ids = list(accessible_by_id.keys())

        topic_http, rag_res = await asyncio.gather(
            http_post_json(
                f"{document_service_url()}/documents/internal/search-topic",
                headers=headers,
                json_body={
                    "query": keyword,
                    "documentIds": accessible_doc_ids,
                    "matchMode": "all_words",
                    "returnAllChapters": True,
                    "limit": 60,
                },
                timeout=3.5,
            ),
            http_post_json(
                f"{rag_service_url()}/query-context",
                headers=headers,
                json_body={
                    "query": keyword,
                    "documentIds": accessible_doc_ids,
                    "top_k": 20,
                    "use_mmr": True,
                    "expand_context": False,
                },
                timeout=10.0,
            ),
            return_exceptions=True,
        )

        if isinstance(topic_http, dict) and ("chapterMatches" in topic_http or "chapters" in topic_http):
            chap_rows = topic_http.get("chapterMatches") or topic_http.get("chapters") or []
        elif is_cross_db_fallback_allowed():
            chap_rows = await asyncio.to_thread(fallback_doc_chapters, None, None, db_query)
        else:
            chap_rows = []

        if isinstance(chap_rows, list):
            for ch in chap_rows:
                did = str(ch.get("document_id") or ch.get("documentId") or "").strip()
                ch_title = str(ch.get("title") or "").strip()
                if did in accessible_by_id and ch_title:
                    c_score = match_text_score(keyword, ch_title)
                    if c_score > 0.0 and did not in topic_hits:
                        entry = dict(accessible_by_id[did])
                        entry["matchSource"] = "chapter_title"
                        entry["matchedChapter"] = ch_title
                        topic_hits[did] = {"score": c_score + 0.5, "entry": entry}

        if isinstance(rag_res, dict):
            raw_chunks = rag_res.get("citationCards") or rag_res.get("chunks") or []
            for rank_idx, rc in enumerate(raw_chunks):
                if not isinstance(rc, dict):
                    continue
                did = str(rc.get("document_id") or rc.get("documentId") or "").strip()
                if did not in accessible_by_id:
                    continue
                raw_rel = rc.get("relevanceScore")
                rel_score = float(raw_rel or 0.0)
                lex_score = float(rc.get("lexicalScore") or 0.0)
                if raw_rel is not None and rel_score < 68.0 and lex_score < 40.0:
                    continue
                chap_r = str(rc.get("chapter") or "")
                snippet = str(rc.get("highlightExcerpt") or rc.get("textSnippet") or rc.get("text") or "").strip()
                doc_name_r = str(accessible_by_id[did].get("name") or "")
                phrase_hit, tok_cov, n_toks = _topic_lexical_grounding(keyword, f"{doc_name_r} {chap_r} {snippet}")
                if n_toks >= 2 and not phrase_hit:
                    if n_toks >= 3:
                        ok_sem = (tok_cov >= 0.75 and (raw_rel is None or rel_score >= 70.0)) or (tok_cov >= 0.50 and rel_score >= 85.0)
                    else:
                        ok_sem = (tok_cov >= 1.0 and (raw_rel is None or rel_score >= 68.0)) or (tok_cov >= 0.50 and rel_score >= 82.0)
                    if not ok_sem:
                        continue
                norm_rag = (max(0.25, rel_score / 100.0) if rel_score > 0.0 else max(0.2, 0.7 - rank_idx * 0.05)) + (0.35 if phrase_hit else 0.0)
                prev = topic_hits.get(did)
                if not prev or norm_rag > prev["score"]:
                    entry = dict(accessible_by_id[did])
                    entry["matchSource"] = "content_rag"
                    entry["matchedChapter"] = chap_r
                    if snippet:
                        entry["matchedSnippet"] = snippet[:220]
                    topic_hits[did] = {"score": norm_rag, "entry": entry}

        clean_kw = " ".join(keyword.lower().split())
        if accessible_doc_ids and len(clean_kw) >= 4:
            if isinstance(topic_http, dict) and ("chunkMatches" in topic_http or "chunks" in topic_http):
                chunk_rows = topic_http.get("chunkMatches") or topic_http.get("chunks") or []
                http_hit_counts = topic_http.get("chunkHitCounts") or {}
            elif is_cross_db_fallback_allowed():
                def _scan_chunks_exact_sql_sync() -> List[Dict[str, Any]]:
                    placeholders = ", ".join(["?"] * len(accessible_doc_ids))
                    words = [w for w in clean_kw.split() if len(w) >= 3]
                    if len(words) >= 4:
                        top_words = sorted(set(words), key=lambda w: (-len(w), w))[:4]
                        cond = " AND ".join(["LOWER(text_snippet) LIKE ? ESCAPE '!'" for _ in top_words])
                        params: Tuple[Any, ...] = tuple(accessible_doc_ids) + tuple(f"%{escape_like(w)}%" for w in top_words)
                    else:
                        cond = "LOWER(text_snippet) LIKE ? ESCAPE '!'"
                        params = tuple(accessible_doc_ids) + (f"%{escape_like(clean_kw)}%",)
                    return fallback_query_doc_chunks(
                        f"SELECT document_id, chapter, text_snippet FROM document_chunks "
                        f"WHERE document_id IN ({placeholders}) AND ({cond}) "
                        f"ORDER BY document_id, page_number ASC LIMIT 60",
                        params,
                        db_query_fn=db_query,
                    )
                chunk_rows = await asyncio.to_thread(_scan_chunks_exact_sql_sync)
                http_hit_counts = {}
            else:
                chunk_rows = []
                http_hit_counts = {}

            exact_counts: Dict[str, int] = {}
            best_chunk_by_doc: Dict[str, Dict[str, Any]] = {}
            for ch in chunk_rows:
                did = str(ch.get("document_id") or ch.get("documentId") or "").strip()
                if did not in accessible_by_id:
                    continue
                cnt_inc = int(ch.get("hitCount") or 1)
                exact_counts[did] = max(int(http_hit_counts.get(did) or 0), exact_counts.get(did, 0) + cnt_inc)
                if did not in best_chunk_by_doc:
                    best_chunk_by_doc[did] = ch

            for did, ch in best_chunk_by_doc.items():
                snippet = str(ch.get("text_snippet") or ch.get("textSnippet") or "").strip()
                chap_t = str(ch.get("chapter") or "").strip()
                doc_name_c = str(accessible_by_id[did].get("name") or "")
                phrase_hit, tok_cov, n_toks = _topic_lexical_grounding(keyword, f"{doc_name_c} {chap_t} {snippet}")
                has_full_phrase = phrase_hit or clean_kw in snippet.lower() or clean_kw in chap_t.lower()
                hit_cnt = exact_counts[did]
                if n_toks >= 3 and not has_full_phrase:
                    if (tok_cov < 0.75 or hit_cnt < 3) and match_text_score(keyword, chap_t) <= 0.0:
                        continue
                boosted = (1.15 if has_full_phrase else 0.72) + min(0.85, math.log1p(hit_cnt) * 0.20)
                prev = topic_hits.get(did)
                if not prev or boosted > prev["score"]:
                    entry = dict(accessible_by_id[did])
                    entry["matchSource"] = "chunk_lexical"
                    entry["topicHitCount"] = hit_cnt
                    entry["matchedChapter"] = chap_t
                    pos = snippet.lower().find(clean_kw) if clean_kw else -1
                    if pos > 120:
                        start_pos = max(0, pos - 80)
                        entry["matchedSnippet"] = ("..." if start_pos > 0 else "") + snippet[start_pos:start_pos + 220]
                    else:
                        entry["matchedSnippet"] = snippet[:220]
                    topic_hits[did] = {"score": boosted, "entry": entry}

        if topic_hits:
            max_lex_hits = max(
                (int(v["entry"].get("topicHitCount") or 0) for v in topic_hits.values()),
                default=0,
            )
            if max_lex_hits >= 10:
                pruned_hits = {
                    did: v
                    for did, v in topic_hits.items()
                    if not (
                        v["entry"].get("matchSource") == "chunk_lexical"
                        and (
                            (
                                int(v["entry"].get("topicHitCount") or 0) <= 2
                                and int(v["entry"].get("topicHitCount") or 0) * 6 <= max_lex_hits
                            )
                            or (
                                max_lex_hits >= 50
                                and int(v["entry"].get("topicHitCount") or 0) * 15 <= max_lex_hits
                            )
                        )
                    )
                }
                if pruned_hits:
                    topic_hits = pruned_hits
            ordered_topic = sorted(topic_hits.values(), key=lambda x: x["score"], reverse=True)
            filtered = [x["entry"] for x in ordered_topic]

    own_count = sum(1 for d in filtered if not d["isShared"])
    shared_count = sum(1 for d in filtered if d["isShared"])
    docs_out = filtered[offset : offset + lim]
    next_off = (offset + len(docs_out)) if (offset + len(docs_out)) < len(filtered) else None
    first_id = str(docs_out[0]["id"]) if docs_out else ""
    extra_out: Dict[str, Any] = {
        "count": len(filtered),
        "ownCount": own_count,
        "sharedCount": shared_count,
        "totalAvailable": total_own + total_shared,
        "totalOwnAvailable": total_own,
        "totalSharedAvailable": total_shared,
        "matchSource": match_source,
        "offset": offset,
        "limit": lim,
        "hasMore": next_off is not None,
        "nextOffset": next_off,
        "truncated": next_off is not None,
    }
    if match_source == "topic_rag" and accessible_catalog:
        extra_out["catalogPreview"] = accessible_catalog[:25]
    if keyword and not filtered and accessible_catalog:
        extra_out["note"] = (
            f"Không tìm thấy giáo trình khớp theo tên hoặc nội dung cho '{keyword}'. "
            f"Kho hiện có {total_own} giáo trình cá nhân và {total_shared} giáo trình dùng chung "
            "(xem danh sách giáo trình hiện có trong thư viện với từ khóa rỗng keyword='' để chọn đúng tài liệu)."
        )
    return norm_result(
        True,
        item_id=first_id,
        items=docs_out,
        extra=extra_out,
    )


def _read_doc_meta_and_chapters_sync(doc_id: str) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {"doc": None, "chapters": []}
    doc_rows = fallback_get_documents_by_ids(
        [doc_id],
        columns="id, user_id, name, is_shared",
        db_query_fn=db_query,
        require_store=False,
    )
    chapters = fallback_doc_chapters(doc_id=doc_id, db_query_fn=db_query, require_store=False)
    return {"doc": doc_rows[0] if doc_rows else None, "chapters": chapters}


def _read_doc_pages_sync(doc_id: str, start_page: int, end_page: int, chap_q: str) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    if chap_q:
        return fallback_query_doc_chunks(
            "SELECT page_number, chapter, text_snippet FROM document_chunks "
            "WHERE document_id = ? AND LOWER(chapter) LIKE ? ESCAPE '!' ORDER BY page_number ASC LIMIT 8",
            (doc_id, f"%{escape_like(chap_q.lower())}%"),
            db_query_fn=db_query,
        )
    return fallback_query_doc_chunks(
        "SELECT page_number, chapter, text_snippet FROM document_chunks "
        "WHERE document_id = ? AND page_number BETWEEN ? AND ? ORDER BY page_number ASC LIMIT 10",
        (doc_id, start_page, end_page),
        db_query_fn=db_query,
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
        http_meta = await http_get_json(chapters_url, headers=headers, timeout=2.5)
    else:
        meta_res = await http_json_with_status("GET", chapters_url, headers=headers, timeout=2.5)
        if meta_res.get("ok"):
            http_meta = meta_res.get("data")
        elif not is_cross_db_fallback_allowed():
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
        http_chunks = await http_get_json(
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
        elif not used_http_meta or is_cross_db_fallback_allowed():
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


def _accessible_doc_ids_sync(uid: str, email: str, doc_id: str | None) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {"error": "", "ids": set()}
    if doc_id:
        rows = fallback_get_documents_by_ids([doc_id], columns="id, user_id, is_shared", db_query_fn=db_query, require_store=False)
        if not rows:
            return {"error": f"DOCUMENT_NOT_FOUND:{doc_id}", "ids": set()}
        if not can_access_document(rows[0], uid, email):
            return {"error": "DOCUMENT_PERMISSION_DENIED", "ids": set()}
    all_rows = fallback_list_documents(columns="id, user_id, is_shared", db_query_fn=db_query)
    return {
        "error": "",
        "ids": {str(r["id"]) for r in all_rows if can_access_document(r, uid, email)},
    }


def _doc_names_by_ids_sync(doc_ids: List[str]) -> Dict[str, str]:
    clean_ids = [str(d).strip() for d in doc_ids if str(d).strip()]
    if not clean_ids or not is_cross_db_fallback_allowed():
        return {}
    rows = fallback_get_documents_by_ids(
        clean_ids,
        columns="id, name",
        db_query_fn=db_query,
        has_store_fn=has_backing_store,
        require_store=True,
    )
    return {str(r.get("id") or ""): str(r.get("name") or "") for r in rows if r.get("id") and r.get("name")}


def _fallback_sql_rag_sync(query: str, doc_id: str | None, top_k: int, uid: str, email: str) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    toks = [t for t in tokenize(query) if len(t) >= 2]
    q_norm = strip_accents(query).strip()
    anchor_toks = sorted(set(toks), key=len, reverse=True)[:4]
    sql = (
        'SELECT c.document_id AS "documentId", d.name AS "documentName", d.user_id, d.is_shared, '
        'c.page_number AS "pageNumber", c.chapter, c.text_snippet AS "textSnippet" '
        "FROM document_chunks c INNER JOIN documents d ON c.document_id = d.id "
        "WHERE 1=1 "
    )
    params: List[Any] = []
    if doc_id:
        sql += "AND c.document_id = ? "
        params.append(doc_id)
    if anchor_toks:
        like_clauses = " OR ".join("LOWER(c.text_snippet) LIKE ? ESCAPE '!'" for _ in anchor_toks)
        sql += f"AND ({like_clauses}) "
        params.extend(f"%{escape_like(t)}%" for t in anchor_toks)
    sql += "LIMIT 120"
    raw = fallback_query_doc_chunks(sql, tuple(params), db_query_fn=db_query)
    scored: List[tuple[int, Dict[str, Any]]] = []
    tok_set = set(toks)
    for rc in raw:
        if not can_access_document(rc, uid, email):
            continue
        snippet = str(rc.get("textSnippet") or rc.get("textsnippet") or rc.get("text_snippet") or "")
        doc_name = str(rc.get("documentName") or rc.get("documentname") or "Giáo trình")
        chap = str(rc.get("chapter") or "")
        page_num = rc.get("pageNumber") or rc.get("pagenumber") or rc.get("page_number") or 1
        hay_norm = strip_accents(f"{doc_name} {chap} {snippet}")
        hits = len(tok_set & set(tokenize(hay_norm)))
        phrase_bonus = 8 if (q_norm and len(q_norm) >= 6 and q_norm in hay_norm) else 0
        scored.append((hits + phrase_bonus, {
            "documentId": str(rc.get("documentId") or rc.get("documentid") or rc.get("document_id") or ""),
            "documentName": doc_name,
            "pageNumber": page_num,
            "chapter": chap,
            "textSnippet": snippet,
        }))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[: top_k * 2]]


_SYS_RAG_PASSPORT_RE = re.compile(r"\[ZONE\s+PASSPORT:[^\]]*\]", re.IGNORECASE)
_SYS_RAG_REPO_PATH_RE = re.compile(
    r"(?:src|services|docs|tests)/[a-zA-Z0-9_./-]+\.(?:json|py|ts|tsx|md)\b",
    re.IGNORECASE,
)


def _humanize_system_source_label(src_path: str) -> str:
    low = (src_path or "").strip().lower()
    if "quantauiaddressmap" in low:
        return "Danh mục tính năng giao diện QuizGen AI"
    if "docs/" in low or low.endswith(".md"):
        return "Tài liệu hướng dẫn hệ thống"
    return "Tri thức hệ thống QuizGen AI"


def _sanitize_system_rag_item(item: Any) -> Any:
    if not isinstance(item, dict):
        return item
    out: Dict[str, Any] = {}
    for k, v in item.items():
        if k in ("chunkId", "zone", "zoneId", "elementId"):
            continue
        if k in ("sourceFile", "source", "path", "file"):
            out[k] = _humanize_system_source_label(str(v or ""))
        elif isinstance(v, str):
            txt = _SYS_RAG_PASSPORT_RE.sub("", v)
            txt = _SYS_RAG_REPO_PATH_RE.sub(lambda m: _humanize_system_source_label(m.group(0)), txt)
            txt, _ = sanitize_ui_leaks(txt)
            out[k] = re.sub(r"\n{3,}", "\n\n", txt).strip()
        else:
            out[k] = v
    return out


async def exec_doc_search_rag(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    scope = str(args.get("scope") or "textbook").strip().lower()
    query = str(args.get("query") or user_message or "").strip()
    if not query:
        return norm_result(False, error="MISSING_SEARCH_QUERY")
    top_k, tk_ok = parse_bounded_int(args.get("top_k"), 5, min_val=1, max_val=12)
    if not tk_ok or top_k is None:
        return norm_result(False, error="INVALID_TOP_K", extra={"hint": "Tham số top_k phải là số nguyên từ 1 đến 12."})

    if scope == "system":
        sys_out = await async_query_system_knowledge(
            query=query,
            top_k=top_k,
            screen=str(ctx.get("currentScreen") or "").strip() or None,
        )
        raw_items = sys_out.get("contexts") or sys_out.get("results") or sys_out.get("matches") or []
        clean_items = (
            [_sanitize_system_rag_item(it) for it in raw_items]
            if isinstance(raw_items, list)
            else []
        )
        clean_extra = dict(sys_out) if isinstance(sys_out, dict) else {}
        for key in ("contexts", "results", "matches"):
            if isinstance(clean_extra.get(key), list):
                clean_extra[key] = [_sanitize_system_rag_item(it) for it in clean_extra[key]]
        return norm_result(
            not bool(sys_out.get("error")),
            items=clean_items,
            error=str(sys_out.get("error") or ""),
            extra=clean_extra,
        )

    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    doc_id = str(args.get("document_id") or args.get("documentId") or ctx.get("documentId") or "").strip() or None
    headers = build_internal_headers(uid, email, str(ctx.get("userRole") or "lecturer"), ctx)

    # HTTP-first accessible documents & name map
    http_names_map: Dict[str, str] = {}
    accessible_ids: set[str] = set()
    used_http_docs = False
    docs_err = ""
    if doc_id:
        if _is_docs_http_get_patched():
            single_doc = await http_get_json(f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, timeout=2.5)
        else:
            r_sd = await http_json_with_status("GET", f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, timeout=2.5)
            single_doc = r_sd.get("data") if r_sd.get("ok") else None
            if not r_sd.get("ok"):
                docs_err = str(r_sd.get("error") or "SERVICE_UNAVAILABLE")
        if isinstance(single_doc, dict) and single_doc.get("id"):
            used_http_docs = True
            if not can_access_document(single_doc, uid, email):
                return norm_result(False, error="DOCUMENT_PERMISSION_DENIED")
            accessible_ids = {str(single_doc["id"])}
            if single_doc.get("name"):
                http_names_map[str(single_doc["id"])] = str(single_doc["name"])
    if not used_http_docs:
        my_url = f"{document_service_url()}/documents"
        if _is_docs_http_get_patched():
            raw_my, raw_shared = await asyncio.gather(
                http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150}, timeout=2.5),
                http_get_json(my_url, headers=headers, params={"scope": "shared", "limit": 250}, timeout=2.5),
            )
        else:
            r_my, r_sh = await asyncio.gather(
                http_json_with_status("GET", my_url, headers=headers, params={"scope": "my", "limit": 150}, timeout=2.5),
                http_json_with_status("GET", my_url, headers=headers, params={"scope": "shared", "limit": 250}, timeout=2.5),
            )
            raw_my = r_my.get("data") if r_my.get("ok") else None
            raw_shared = r_sh.get("data") if r_sh.get("ok") else None
            if not r_my.get("ok") and not r_sh.get("ok"):
                docs_err = str(r_my.get("error") or r_sh.get("error") or docs_err or "SERVICE_UNAVAILABLE")
        my_list = _extract_docs_list(raw_my)
        shared_list = _extract_docs_list(raw_shared)
        if my_list is not None or shared_list is not None:
            used_http_docs = True
            for d in (my_list or []) + (shared_list or []):
                did = str(d.get("id") or "").strip()
                if did:
                    accessible_ids.add(did)
                    if d.get("name"):
                        http_names_map[did] = str(d["name"])
            if doc_id and doc_id not in accessible_ids:
                return norm_result(False, error=f"DOCUMENT_NOT_FOUND:{doc_id}")

    if not used_http_docs:
        if not is_cross_db_fallback_allowed():
            return norm_result(False, error=docs_err or "SERVICE_UNAVAILABLE")
        acc = await asyncio.to_thread(_accessible_doc_ids_sync, uid, email, doc_id)
        if acc["error"]:
            return norm_result(False, error=acc["error"])
        accessible_ids = acc["ids"]

    payload: Dict[str, Any] = {"query": query, "top_k": top_k * 2, "use_mmr": True, "expand_context": True}
    if doc_id:
        payload["document_id"] = doc_id
    elif accessible_ids:
        payload["documentIds"] = sorted(accessible_ids)[:250]

    chunks: List[Dict[str, Any]] = []
    rag_http_err = ""
    if _is_docs_http_post_patched():
        rag_data = await http_post_json(f"{rag_service_url()}/query-context", headers=headers, json_body=payload, timeout=12.0)
    else:
        r_rag = await http_json_with_status("POST", f"{rag_service_url()}/query-context", headers=headers, json_body=payload, timeout=12.0)
        rag_data = r_rag.get("data") if r_rag.get("ok") else None
        if not r_rag.get("ok"):
            rag_http_err = str(r_rag.get("error") or "SERVICE_UNAVAILABLE")
    if isinstance(rag_data, dict):
        raw_chunks = rag_data.get("chunks") or rag_data.get("contexts") or rag_data.get("citationCards") or []
        if accessible_ids:
            chunks = [
                rc for rc in raw_chunks
                if str(rc.get("document_id") or rc.get("documentId") or doc_id or "") in accessible_ids
            ]
        else:
            chunks = list(raw_chunks)

    if not chunks:
        topic_body: Dict[str, Any] = {"query": query, "matchMode": "any_token", "limit": top_k * 2}
        if doc_id:
            topic_body["documentIds"] = [doc_id]
        elif accessible_ids:
            topic_body["documentIds"] = sorted(accessible_ids)[:250]
        topic_http_err = ""
        if _is_docs_http_post_patched():
            http_topic = await http_post_json(
                f"{document_service_url()}/documents/internal/search-topic",
                headers=headers,
                json_body=topic_body,
                timeout=3.5,
            )
        else:
            r_top = await http_json_with_status(
                "POST",
                f"{document_service_url()}/documents/internal/search-topic",
                headers=headers,
                json_body=topic_body,
                timeout=3.5,
            )
            http_topic = r_top.get("data") if r_top.get("ok") else None
            if not r_top.get("ok"):
                topic_http_err = str(r_top.get("error") or "SERVICE_UNAVAILABLE")
        if isinstance(http_topic, dict) and isinstance(http_topic.get("chunkMatches"), list):
            chunks = list(http_topic["chunkMatches"])[: top_k * 2]
        elif is_cross_db_fallback_allowed():
            chunks = await asyncio.to_thread(_fallback_sql_rag_sync, query, doc_id, top_k, uid, email)
        elif rag_http_err and topic_http_err:
            return norm_result(False, error=rag_http_err or topic_http_err or "SERVICE_UNAVAILABLE")

    doc_ids_found = [
        str(rc.get("documentId") or rc.get("document_id") or doc_id or "").strip()
        for rc in chunks[:top_k]
        if (rc.get("documentId") or rc.get("document_id") or doc_id)
    ]
    missing_ids = [did for did in dict.fromkeys(doc_ids_found) if did not in http_names_map]
    doc_names_map = dict(http_names_map)
    if missing_ids:
        batch_meta = await http_post_json(
            f"{document_service_url()}/documents/internal/batch-meta",
            headers=headers,
            json_body={"documentIds": missing_ids},
            timeout=2.5,
        )
        if isinstance(batch_meta, dict) and isinstance(batch_meta.get("documents"), dict):
            for did, dinfo in batch_meta["documents"].items():
                if isinstance(dinfo, dict) and dinfo.get("name"):
                    doc_names_map[str(did)] = str(dinfo["name"])
        still_missing = [did for did in missing_ids if did not in doc_names_map]
        if still_missing:
            doc_names_map.update(await asyncio.to_thread(_doc_names_by_ids_sync, still_missing))

    condensed: List[Dict[str, Any]] = []
    rag_sources: List[Dict[str, Any]] = []
    for rc in chunks[:top_k]:
        rc_doc_id = str(rc.get("documentId") or rc.get("document_id") or doc_id or "").strip()
        raw_dname = str(rc.get("documentName") or rc.get("document_name") or "").strip()
        d_name = doc_names_map.get(rc_doc_id) or (raw_dname if raw_dname and raw_dname != "Giáo trình" else "") or "Giáo trình"
        p_num = rc.get("pageNumber") or rc.get("page_number") or 1
        chap = rc.get("chapter") or ""
        excerpt = rc.get("text") or rc.get("textSnippet") or rc.get("highlightExcerpt") or ""
        condensed.append({"documentId": rc_doc_id, "documentName": d_name, "pageNumber": p_num, "chapter": chap, "excerpt": str(excerpt)[:1200]})
        rag_sources.append({"documentName": d_name, "pageNumber": p_num, "chapter": chap})

    return norm_result(
        True,
        item_id=doc_id or (doc_ids_found[0] if doc_ids_found else ""),
        items=condensed,
        rag_sources=rag_sources,
        extra={"query": query, "matches": condensed, "chunks": condensed},
    )


def _doc_v3_result(
    action: str,
    doc_id: str,
    doc_name: str,
    intent_summary: str,
    params: Dict[str, Any],
    delta: Dict[str, Any],
    *,
    action_type: str = "v3_command",
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    v3_cmd = {
        "commandId": "doc.manage",
        "command": "doc.manage",
        "targetScreen": "upload",
        "syncDomain": "textbook",
        "params": params,
        "deltaPayload": delta,
    }
    vh_data: Dict[str, Any] = {
        "targetScreen": "upload",
        "actionType": action_type,
        "targetName": doc_name,
        "intentSummary": intent_summary,
        "payload": params,
        "v3Command": v3_cmd,
    }
    if action_type == "v3_command":
        vh_data["commandId"] = "doc.manage"
        vh_data["params"] = params
    return norm_result(
        True,
        item_id=doc_id,
        action={"type": "virtual_hands", "data": vh_data},
        extra={"v3_command": v3_cmd, **(extra or {})},
    )


def _read_chat_upload_bytes_safe(base_dir: str, rel_or_url: str) -> Optional[Tuple[str, bytes]]:
    clean = str(rel_or_url or "").split("?", 1)[0].strip()
    fname = os.path.basename(clean)
    if not fname or fname in (".", ".."):
        return None
    real_base = os.path.realpath(base_dir)
    real_target = os.path.realpath(os.path.join(real_base, fname))
    if os.path.commonpath([real_base, real_target]) != real_base or not os.path.isfile(real_target):
        return None
    with open(real_target, "rb") as fh:
        return fname, fh.read()


async def _exec_upload_from_chat(
    args: Dict[str, Any],
    ctx: Dict[str, Any],
    uid: str,
    email: str,
    role: str,
) -> Dict[str, Any]:
    import httpx
    try:
        from ...copilot_media import CHAT_UPLOADS_DIR
    except (ImportError, ValueError):
        try:
            from src.copilot_media import CHAT_UPLOADS_DIR
        except ImportError:
            from copilot_media import CHAT_UPLOADS_DIR

    atts = list(ctx.get("_chatAttachments") or ctx.get("chatAttachments") or [])
    if not atts:
        return norm_result(False, error="MISSING_MEDIA_ATTACHMENT")
    doc_att = next(
        (
            a for a in atts
            if isinstance(a, dict)
            and (a.get("url") or a.get("fileUrl") or a.get("storedName"))
            and str(a.get("type") or "").lower() != "textbook"
        ),
        None,
    )
    if not isinstance(doc_att, dict):
        return norm_result(False, error="MISSING_MEDIA_ATTACHMENT")
    ref_url = str(doc_att.get("storedName") or doc_att.get("url") or doc_att.get("fileUrl") or "")
    loaded = await asyncio.to_thread(_read_chat_upload_bytes_safe, CHAT_UPLOADS_DIR, ref_url)
    if loaded is None:
        return norm_result(False, error="MISSING_MEDIA_ATTACHMENT")
    stored_name, file_bytes = loaded
    raw_display_name = str(args.get("documentName") or args.get("name") or doc_att.get("name") or stored_name).strip()
    nfc_name = unicodedata.normalize("NFC", raw_display_name)
    mime = str(doc_att.get("fileType") or doc_att.get("mimeType") or "application/octet-stream").strip()
    form_data: Dict[str, str] = {}
    if args.get("scanLanguage"):
        form_data["scan_language"] = str(args["scanLanguage"]).strip()
    if args.get("parentDocumentId"):
        form_data["parent_document_id"] = str(args["parentDocumentId"]).strip()
    if args.get("versionNote"):
        form_data["version_note"] = str(args["versionNote"]).strip()
    headers = build_internal_headers(uid, email, role, ctx)
    headers.pop("Content-Type", None)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{document_service_url()}/upload",
                headers=headers,
                files={"file": (nfc_name, file_bytes, mime)},
                data=form_data,
            )
    except Exception:
        return norm_result(False, error="SERVICE_UNAVAILABLE")
    if resp.status_code not in (200, 201, 202):
        return norm_result(False, error=f"HTTP_{resp.status_code}")
    try:
        rdata = resp.json() if resp.content else {}
    except Exception:
        rdata = {}
    new_doc_id = str(rdata.get("id") or rdata.get("document_id") or rdata.get("documentId") or "").strip()
    if not new_doc_id:
        return norm_result(False, error="UPLOAD_FROM_CHAT_FAILED")
    delta = {
        "action": "upload_from_chat",
        "documentId": new_doc_id,
        "documentName": str(rdata.get("name") or nfc_name),
        "status": str(rdata.get("status") or "processing"),
        "alreadyExecutedByBackend": True,
    }
    return _doc_v3_result(
        new_doc_id,
        delta["documentName"],
        "upload_from_chat",
        f"Tải tệp '{delta['documentName']}' từ hội thoại lên kho giáo trình",
        delta,
        delta,
        extra={"document": rdata, "status": delta["status"]},
    )


async def exec_doc_manage(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    """Quản lý giáo trình hợp nhất (`doc.manage`)."""
    raw_act = str(args.get("action") or args.get("operation") or args.get("op") or "preview").strip().lower()
    act_alias = {
        "inspect": "preview",
        "open_preview": "preview",
        "update_meta": "update",
        "rename": "update",
        "toggle_share": "share",
        "cancel": "cancel_ocr",
        "set_default": "set_default_version",
        "approve": "approve_hod",
        "resolve_duplicate": "resolve_similar",
    }
    action = act_alias.get(raw_act, raw_act)
    valid_actions = (
        "preview", "update", "share", "share_email", "delete",
        "confirm_ocr", "cancel_ocr", "retry", "reprocess",
        "analyze_metadata", "set_default_version", "resolve_similar", "report", "appeal", "approve_hod",
        "upload_from_chat",
    )
    if action not in valid_actions:
        return norm_result(False, error=f"UNSUPPORTED_DOC_ACTION:{raw_act}")

    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    if action != "preview" and not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    if action == "upload_from_chat":
        return await _exec_upload_from_chat(args, ctx, uid, email, role)

    doc_id = str(args.get("documentId") or args.get("document_id") or args.get("versionId") or args.get("version_id") or args.get("id") or "").strip()
    doc_name = str(args.get("documentName") or args.get("document_name") or args.get("targetName") or "").strip()
    if not doc_id and not doc_name:
        return norm_result(False, error="MISSING_DOCUMENT_TARGET")

    headers = build_internal_headers(uid, email, role, ctx)
    doc_meta: Optional[Dict[str, Any]] = None
    if doc_id:
        res_single = await http_get_json(f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, timeout=2.5)
        if isinstance(res_single, dict) and res_single.get("id"):
            doc_meta = res_single
    if doc_meta is None:
        my_raw = await http_get_json(f"{document_service_url()}/documents", headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "false"}, timeout=2.5)
        shared_raw = (
            await http_get_json(f"{document_service_url()}/documents", headers=headers, params={"scope": "shared", "limit": 200, "group_by_lineage": "false"}, timeout=2.5)
            if action in ("preview", "share_email", "report", "approve_hod")
            else None
        )
        my_rows = _extract_docs_list(my_raw)
        shared_rows = _extract_docs_list(shared_raw) or []
        if my_rows is not None or (shared_raw is not None):
            pool = (my_rows or []) + shared_rows
        elif is_cross_db_fallback_allowed() and has_backing_store(DOCS_DB):
            pool = await asyncio.to_thread(_fetch_docs_sync)
            pool = [r for r in pool if can_access_document(r, uid, email)]
        else:
            pool = []

        if doc_id:
            doc_meta = next((r for r in pool if str(r.get("id") or "").strip() == doc_id), None)
        elif doc_name and pool:
            scored = [(-match_text_score(doc_name, str(r.get("name") or "")), i, r) for i, r in enumerate(pool)]
            scored = [s for s in scored if -s[0] > 0.0]
            scored.sort(key=lambda x: (x[0], x[1]))
            if action != "preview" and len(scored) >= 2:
                dn_low = unicodedata.normalize("NFC", doc_name.strip().lower())
                exact = [
                    s for s in scored
                    if unicodedata.normalize("NFC", str(s[2].get("name") or "").strip().lower()) == dn_low or -s[0] >= 0.95
                ]
                if len(exact) == 1:
                    doc_meta = exact[0][2]
                else:
                    return norm_result(
                        False,
                        error="AMBIGUOUS_DOCUMENT",
                        extra={
                            "candidates": [
                            {
                                "id": s[2].get("id"),
                                "name": s[2].get("name"),
                                "versionNumber": int(s[2].get("versionNumber") or s[2].get("version_number") or 1),
                            }
                            for s in scored[:6]
                        ],
                            "hint": f"Tìm thấy {len(scored)} giáo trình khớp '{doc_name}'. Thầy/Cô vui lòng nêu rõ tên đầy đủ của giáo trình cần thao tác ạ.",
                        },
                    )
            else:
                doc_meta = scored[0][2] if scored else None

    if not isinstance(doc_meta, dict) or not doc_meta.get("id"):
        return norm_result(False, item_id=doc_id, error=f"DOCUMENT_NOT_FOUND:{doc_id or doc_name}")

    doc_id = str(doc_meta.get("id") or doc_id).strip()
    doc_name = str(doc_meta.get("name") or doc_name or "Giáo trình").strip()
    is_shared_doc = bool(doc_meta.get("is_shared") if "is_shared" in doc_meta else doc_meta.get("isShared"))
    owner_keys = _expand_owner_alias_keys(uid, email)
    row_keys = _expand_owner_alias_keys(str(doc_meta.get("userId") or doc_meta.get("user_id") or ""))
    is_owner_or_admin = (role == "admin") or bool(row_keys and (row_keys & owner_keys))

    if action == "preview":
        if not can_access_document(doc_meta, uid, email):
            return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")
        if doc_meta.get("hasOriginalFile") is False:
            raw_page = args.get("pageNumber")
            req_page = int(raw_page) if isinstance(raw_page, (int, float)) and int(raw_page) > 0 else None
            read_res = await exec_doc_read_pages(
                {"document_id": doc_id, "start_page": req_page or 1, "end_page": req_page or 3, "include_chapters": True},
                ctx,
                user_message,
            )
            fb_pages = (read_res.get("pages") or read_res.get("items") or []) if isinstance(read_res, dict) else []
            return norm_result(
                False,
                item_id=doc_id,
                error="ORIGINAL_FILE_MISSING_404",
                extra={
                    "httpStatus": 404,
                    "documentId": doc_id,
                    "documentName": doc_name,
                    "requestedPage": req_page,
                    "hasExtractedText": bool(fb_pages),
                    "fallbackPages": fb_pages[:4],
                    "rag_sources": (read_res.get("rag_sources") or []) if isinstance(read_res, dict) else [],
                },
            )
        page_num = args.get("pageNumber")
        cmd_params = {"action": "preview", "documentId": doc_id, "documentName": doc_name, **({"pageNumber": page_num} if page_num is not None else {})}
        return _doc_v3_result("preview", doc_id, doc_name, f"Mở xem giáo trình {doc_name}", cmd_params, cmd_params, action_type="open_document_preview")

    if action == "share_email":
        if not is_shared_doc and not is_owner_or_admin:
            return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")
        rec_one = str(args.get("shareWith") or args.get("recipientEmail") or args.get("recipient_email") or args.get("email") or "").strip()
        rec_many = args.get("recipientEmails") or args.get("recipient_emails") or args.get("emails") or []
        if isinstance(rec_many, str):
            rec_many = [x.strip() for x in re.split(r"[,;\s]+", rec_many) if x.strip()]
        if not rec_one and not rec_many:
            return norm_result(False, item_id=doc_id, error="MISSING_RECIPIENT_EMAIL")
        share_body: Dict[str, Any] = {
            **({"recipient_email": rec_one} if rec_one else {}),
            **({"recipient_emails": rec_many} if rec_many else {}),
            "message": str(args.get("message") or "").strip(),
            "attach_file": bool(parse_bool_arg(args.get("attachFile") if args.get("attachFile") is not None else args.get("attach_file"), default=False)),
        }
        res_em = await http_json_with_status("POST", f"{document_service_url()}/documents/{quote(doc_id, safe='')}/share-email", headers=headers, json_body=share_body, timeout=10.0)
        if not res_em.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_em.get("error") or "SHARE_EMAIL_FAILED"))
        cmd_params = {"action": "share_email", "documentId": doc_id, "documentName": doc_name, "alreadyExecutedByBackend": True}
        return _doc_v3_result("share_email", doc_id, doc_name, f"Chia sẻ giáo trình {doc_name} qua email", cmd_params, {**cmd_params, "shareResult": res_em.get("data")}, extra={"shareResult": res_em.get("data")})

    if action == "report":
        if not can_access_document(doc_meta, uid, email):
            return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")
        reason = str(args.get("reason") or args.get("message") or "").strip()
        if len(reason) < 5:
            return norm_result(False, item_id=doc_id, error="MISSING_REPORT_REASON", extra={"hint": "Vui lòng nhập lý do báo cáo tối thiểu 5 ký tự."})
        rep_body: Dict[str, Any] = {"category": str(args.get("category") or "font_or_math_error").strip(), "reason": reason}
        if args.get("pageHint"):
            rep_body["pageHint"] = str(args["pageHint"]).strip()
        res_rep = await http_json_with_status("POST", f"{document_service_url()}/documents/{quote(doc_id, safe='')}/report", headers=headers, json_body=rep_body, timeout=5.0)
        if not res_rep.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_rep.get("error") or "DOCUMENT_REPORT_FAILED"))
        cmd_params = {"action": "report", "documentId": doc_id, "documentName": doc_name, "alreadyExecutedByBackend": True}
        return _doc_v3_result("report", doc_id, doc_name, f"Báo cáo giáo trình {doc_name}", cmd_params, {**cmd_params, "report": res_rep.get("data")}, extra={"report": res_rep.get("data")})

    if action == "approve_hod":
        want_app = parse_bool_arg(args.get("isApproved") if args.get("isApproved") is not None else args.get("is_approved"), default=True)
        res_hod = await http_json_with_status("POST", f"{document_service_url()}/documents/{quote(doc_id, safe='')}/approve", headers=headers, json_body={"is_approved": bool(True if want_app is None else want_app)}, timeout=5.0)
        if not res_hod.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_hod.get("error") or "DOCUMENT_HOD_APPROVE_FAILED"))
        cmd_params = {"action": "approve_hod", "documentId": doc_id, "documentName": doc_name, "isApproved": bool(want_app), "alreadyExecutedByBackend": True}
        return _doc_v3_result("approve_hod", doc_id, doc_name, f"Thẩm định chuẩn HOD cho {doc_name}", cmd_params, {**cmd_params, **(res_hod.get("data") or {})}, extra=res_hod.get("data") if isinstance(res_hod.get("data"), dict) else None)

    if not is_owner_or_admin:
        return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")

    if action == "delete":
        del_scope = str(args.get("deleteScope") or args.get("delete_scope") or args.get("scope") or "version").strip().lower()
        if del_scope not in ("version", "lineage"):
            del_scope = "version"
        res_del = await http_json_with_status(
            "DELETE",
            f"{document_service_url()}/documents/{quote(doc_id, safe='')}",
            headers=headers,
            params={"scope": del_scope},
            timeout=6.0,
        )
        if not res_del.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_del.get("error") or "DOCUMENT_DELETE_FAILED"))
        cmd_params = {"action": "delete", "documentId": doc_id, "documentName": doc_name, "deleteScope": del_scope, "alreadyExecutedByBackend": True}
        delta = {"action": "delete", "id": doc_id, "documentId": doc_id, "documentName": doc_name, "deleteScope": del_scope, "deleted": True}
        return _doc_v3_result("delete", doc_id, doc_name, f"Xóa giáo trình {doc_name}", cmd_params, delta, action_type="delete_document")

    if action == "resolve_similar":
        res_act_val = str(args.get("resolveAction") or args.get("resolve_action") or args.get("mode") or "").strip().lower()
        if res_act_val not in ("attach_lineage", "keep_independent", "discard_use_existing"):
            return norm_result(
                False,
                item_id=doc_id,
                error="INVALID_RESOLVE_ACTION",
                extra={"hint": "Vui lòng chọn cách xử lý trùng lặp: ghép vào Đời sách, lưu độc lập hoặc hủy dùng bản đã có."},
            )
        res_body: Dict[str, Any] = {"action": res_act_val}
        v_note = str(args.get("versionNote") or args.get("version_note") or args.get("message") or "").strip()
        if v_note:
            res_body["version_note"] = v_note[:300]
        res_sim = await http_json_with_status(
            "POST",
            f"{document_service_url()}/documents/{quote(doc_id, safe='')}/resolve-similar",
            headers=headers,
            json_body=res_body,
            timeout=10.0,
        )
        if not res_sim.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_sim.get("error") or "DOCUMENT_RESOLVE_SIMILAR_FAILED"))
        rdata = res_sim.get("data") if isinstance(res_sim.get("data"), dict) else {}
        cmd_params = {
            "action": "resolve_similar",
            "documentId": doc_id,
            "documentName": doc_name,
            "resolveAction": res_act_val,
            "alreadyExecutedByBackend": True,
        }
        return _doc_v3_result("resolve_similar", doc_id, doc_name, f"Xác nhận xử lý trùng lặp cho {doc_name}", cmd_params, {**cmd_params, **rdata}, extra=rdata)

    if action in ("confirm_ocr", "cancel_ocr", "retry", "reprocess", "analyze_metadata", "set_default_version", "appeal"):
        base_doc_url = f"{document_service_url()}/documents"
        if action == "confirm_ocr":
            ocr_act = str(args.get("ocrAction") or args.get("mode") or "proceed").strip().lower()
            res_act = await http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/confirm-ocr", headers=headers, json_body={"action": ocr_act}, timeout=8.0)
            lbl = f"{'Xác nhận quét OCR' if ocr_act in ('proceed', 'accept', 'confirm') else 'Hủy quét OCR'} {doc_name}"
        elif action == "cancel_ocr":
            res_act = await http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/cancel", headers=headers, timeout=5.0)
            lbl = f"Dừng xử lý giáo trình {doc_name}"
        elif action == "retry":
            ep_retry = "retry-scan" if str(doc_meta.get("status") or "").lower() == "cancelled" else "retry"
            res_act = await http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/{ep_retry}", headers=headers, timeout=8.0)
            if not res_act.get("ok") and ep_retry == "retry":
                res_act = await http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/retry-scan", headers=headers, timeout=8.0)
            lbl = f"Chạy lại xử lý giáo trình {doc_name}"
        elif action == "reprocess":
            rep_mode = str(args.get("mode") or "unified").strip().lower()
            bg_flag = parse_bool_arg(args.get("background"), default=True)
            res_act = await http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/reprocess", headers=headers, params={"mode": rep_mode, "background": bool(True if bg_flag is None else bg_flag)}, timeout=12.0)
            lbl = f"Xử lý lại font/RAG giáo trình {doc_name}"
        elif action == "analyze_metadata":
            res_act = await http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/analyze-metadata", headers=headers, timeout=10.0)
            lbl = f"AI phân tích siêu dữ liệu {doc_name}"
        elif action == "set_default_version":
            vid = str(args.get("versionId") or args.get("version_id") or doc_id).strip()
            res_act = await http_json_with_status("POST", f"{base_doc_url}/{quote(vid, safe='')}/set-default-version", headers=headers, timeout=5.0)
            lbl = f"Đặt bản mặc định cho {doc_name}"
        else:  # appeal
            reason = str(args.get("reason") or args.get("message") or "").strip()
            if len(reason) < 8:
                return norm_result(False, item_id=doc_id, error="MISSING_APPEAL_REASON", extra={"hint": "Vui lòng nhập giải trình khiếu nại tối thiểu 8 ký tự."})
            res_act = await http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/appeal", headers=headers, json_body={"reason": reason}, timeout=6.0)
            lbl = f"Gửi khiếu nại kiểm duyệt {doc_name}"

        if not res_act.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_act.get("error") or f"DOCUMENT_{action.upper()}_FAILED"))
        rdata = res_act.get("data") if isinstance(res_act.get("data"), dict) else {}
        cmd_params = {"action": action, "documentId": doc_id, "documentName": doc_name, "alreadyExecutedByBackend": True}
        return _doc_v3_result(action, doc_id, doc_name, lbl, cmd_params, {**cmd_params, **rdata}, extra=rdata)

    # action in ("update", "share")
    patch_body: Dict[str, Any] = {}
    new_name = str(args.get("name") or args.get("newName") or args.get("title") or "").strip()
    if new_name:
        patch_body["name"] = new_name
    for src_k, dst_k in (("author", "author_name"), ("authorName", "author_name"), ("author_name", "author_name"), ("subject", "subject"), ("major", "major"), ("faculty", "faculty"), ("university", "university"), ("academicLevel", "academic_level"), ("academic_level", "academic_level"), ("sharingScope", "sharing_scope"), ("sharing_scope", "sharing_scope")):
        if args.get(src_k) is not None and str(args.get(src_k)).strip() != "":
            patch_body[dst_k] = str(args[src_k]).strip()
    raw_shared = args.get("isShared") if args.get("isShared") is not None else args.get("is_shared")
    if raw_shared is not None:
        parsed_sh = parse_bool_arg(raw_shared, default=None)
        if parsed_sh is not None:
            patch_body["is_shared"] = parsed_sh
    elif "sharing_scope" in patch_body:
        sc_low = str(patch_body["sharing_scope"]).strip().lower()
        if sc_low == "private":
            patch_body["is_shared"] = False
        elif sc_low in ("public", "qgroup", "department"):
            patch_body["is_shared"] = True
    elif action == "share":
        patch_body["is_shared"] = True
        patch_body["sharing_scope"] = "public"
    if not patch_body:
        return norm_result(False, item_id=doc_id, error="MISSING_UPDATE_FIELDS")

    raw_apply_scope = str(args.get("applyScope") or args.get("apply_scope") or "lineage").strip().lower()
    apply_scope = "version" if raw_apply_scope == "version" else "lineage"
    has_meta_fields = any(k in patch_body for k in ("name", "author_name", "subject", "major", "faculty", "university", "academic_level"))
    if action == "share" and not has_meta_fields and patch_body.get("sharing_scope", "public") in ("public", "department", "private", None):
        share_req = {
            "is_shared": bool(patch_body.get("is_shared", True)),
            "sharing_scope": str(patch_body.get("sharing_scope") or ("department" if patch_body.get("is_shared", True) else "private")),
            "apply_scope": apply_scope,
        }
        res_upd = await http_json_with_status("POST", f"{document_service_url()}/documents/{quote(doc_id, safe='')}/share", headers=headers, json_body=share_req, timeout=5.0)
    else:
        res_upd = await http_json_with_status("PATCH", f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, json_body=patch_body, timeout=5.0)
    if not res_upd.get("ok"):
        return norm_result(False, item_id=doc_id, error=str(res_upd.get("error") or "DOCUMENT_UPDATE_FAILED"))
    upd_doc = (res_upd.get("data") or {}).get("document") if isinstance(res_upd.get("data"), dict) else {}
    final_name = str((upd_doc or {}).get("name") or patch_body.get("name") or doc_name)
    cmd_params = {"action": action, "documentId": doc_id, "documentName": final_name, "applyScope": apply_scope, **patch_body, "alreadyExecutedByBackend": True}
    delta = {"action": action, "id": doc_id, "documentId": doc_id, "documentName": final_name, "document": upd_doc or patch_body}
    return _doc_v3_result(action, doc_id, final_name, f"Cập nhật giáo trình {final_name}", cmd_params, delta, extra={"document": upd_doc})
