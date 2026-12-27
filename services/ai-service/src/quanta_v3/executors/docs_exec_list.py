# -*- coding: utf-8 -*-
"""Document list & lexical grounding executor."""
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


_DE_FACADE_MOD = None

def _de():
    if _DE_FACADE_MOD is not None:
        return _DE_FACADE_MOD
    from . import docs_exec as _m
    return _m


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
        db_query_fn=_de().db_query,
    )


def _extract_docs_list(payload: Any) -> Optional[List[Dict[str, Any]]]:
    if isinstance(payload, dict) and isinstance(payload.get("documents"), list):
        return [r for r in payload["documents"] if isinstance(r, dict)]
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    return None


def _is_docs_http_get_patched() -> bool:
    return _de().http_get_json is not _de()._orig_docs_http_get


def _is_docs_http_post_patched() -> bool:
    return _de().http_post_json is not _de()._orig_docs_http_post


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
            res = await _de().http_json_with_status("GET", f"{base}/documents/dashboard/summary", headers=headers, params=qparams, timeout=3.0)
            if not res.get("ok") or not isinstance(res.get("data"), dict):
                return norm_result(False, error=str(res.get("error") or "DOC_DASHBOARD_SUMMARY_FAILED"))
            d = res["data"]
            inner = d.get("data") if isinstance(d.get("data"), dict) else d
            return norm_result(True, items=inner.get("sharedDocuments") or [], extra={"summary": inner, **d})
        if scope == "upload_guard":
            res = await _de().http_json_with_status("GET", f"{base}/documents/upload-guard-status", headers=headers, timeout=3.0)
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
        res = await _de().http_json_with_status("GET", f"{base}{ep}", headers=headers, params=qparams, timeout=3.0)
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
                _de().http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "true"}, timeout=2.5),
                _de().http_get_json(my_url, headers=headers, params={"scope": "shared", "limit": 250, "group_by_lineage": "true"}, timeout=2.5),
            )
        else:
            remote_my_raw = await _de().http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "true"}, timeout=2.5)
            remote_shared_raw = None
    else:
        if include_shared:
            r_my, r_sh = await asyncio.gather(
                _de().http_json_with_status("GET", my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "true"}, timeout=2.5),
                _de().http_json_with_status("GET", my_url, headers=headers, params={"scope": "shared", "limit": 250, "group_by_lineage": "true"}, timeout=2.5),
            )
            remote_my_raw = r_my.get("data") if r_my.get("ok") else None
            remote_shared_raw = r_sh.get("data") if r_sh.get("ok") else None
            if not r_my.get("ok") and not r_sh.get("ok"):
                docs_http_err = str(r_my.get("error") or r_sh.get("error") or "SERVICE_UNAVAILABLE")
        else:
            r_my = await _de().http_json_with_status("GET", my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "true"}, timeout=2.5)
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
    elif _de().is_cross_db_fallback_allowed():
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
            _de().http_post_json(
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
            _de().http_post_json(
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
        elif _de().is_cross_db_fallback_allowed():
            chap_rows = await asyncio.to_thread(fallback_doc_chapters, None, None, _de().db_query)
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
            elif _de().is_cross_db_fallback_allowed():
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
                        db_query_fn=_de().db_query,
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
