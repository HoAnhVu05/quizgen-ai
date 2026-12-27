# -*- coding: utf-8 -*-
"""Document RAG semantic/SQL search and system knowledge sanitizer."""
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

from .docs_exec_list import _extract_docs_list, _is_docs_http_get_patched, _is_docs_http_post_patched

_DE_FACADE_MOD = None

def _de():
    if _DE_FACADE_MOD is not None:
        return _DE_FACADE_MOD
    from . import docs_exec as _m
    return _m



_SYS_RAG_PASSPORT_RE = re.compile(r"\[ZONE\s+PASSPORT:[^\]]*\]", re.IGNORECASE)
_SYS_RAG_REPO_PATH_RE = re.compile(
    r"(?:src|services|docs|tests)/[a-zA-Z0-9_./-]+\.(?:json|py|ts|tsx|md)\b",
    re.IGNORECASE,
)


def _accessible_doc_ids_sync(uid: str, email: str, doc_id: str | None) -> Dict[str, Any]:
    if not _de().is_cross_db_fallback_allowed():
        return {"error": "", "ids": set()}
    if doc_id:
        rows = fallback_get_documents_by_ids([doc_id], columns="id, user_id, is_shared", db_query_fn=_de().db_query, require_store=False)
        if not rows:
            return {"error": f"DOCUMENT_NOT_FOUND:{doc_id}", "ids": set()}
        if not can_access_document(rows[0], uid, email):
            return {"error": "DOCUMENT_PERMISSION_DENIED", "ids": set()}
    all_rows = fallback_list_documents(columns="id, user_id, is_shared", db_query_fn=_de().db_query)
    return {
        "error": "",
        "ids": {str(r["id"]) for r in all_rows if can_access_document(r, uid, email)},
    }


def _doc_names_by_ids_sync(doc_ids: List[str]) -> Dict[str, str]:
    clean_ids = [str(d).strip() for d in doc_ids if str(d).strip()]
    if not clean_ids or not _de().is_cross_db_fallback_allowed():
        return {}
    rows = fallback_get_documents_by_ids(
        clean_ids,
        columns="id, name",
        db_query_fn=_de().db_query,
        has_store_fn=_de().has_backing_store,
        require_store=True,
    )
    return {str(r.get("id") or ""): str(r.get("name") or "") for r in rows if r.get("id") and r.get("name")}


def _fallback_sql_rag_sync(query: str, doc_id: str | None, top_k: int, uid: str, email: str) -> List[Dict[str, Any]]:
    if not _de().is_cross_db_fallback_allowed():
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
    raw = fallback_query_doc_chunks(sql, tuple(params), db_query_fn=_de().db_query)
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
        sys_out = await _de().async_query_system_knowledge(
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
            single_doc = await _de().http_get_json(f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, timeout=2.5)
        else:
            r_sd = await _de().http_json_with_status("GET", f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, timeout=2.5)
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
                _de().http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150}, timeout=2.5),
                _de().http_get_json(my_url, headers=headers, params={"scope": "shared", "limit": 250}, timeout=2.5),
            )
        else:
            r_my, r_sh = await asyncio.gather(
                _de().http_json_with_status("GET", my_url, headers=headers, params={"scope": "my", "limit": 150}, timeout=2.5),
                _de().http_json_with_status("GET", my_url, headers=headers, params={"scope": "shared", "limit": 250}, timeout=2.5),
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
        if not _de().is_cross_db_fallback_allowed():
            return norm_result(False, error=docs_err or "SERVICE_UNAVAILABLE")
        acc = await asyncio.to_thread(_de()._accessible_doc_ids_sync, uid, email, doc_id)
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
        rag_data = await _de().http_post_json(f"{rag_service_url()}/query-context", headers=headers, json_body=payload, timeout=12.0)
    else:
        r_rag = await _de().http_json_with_status("POST", f"{rag_service_url()}/query-context", headers=headers, json_body=payload, timeout=12.0)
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
            http_topic = await _de().http_post_json(
                f"{document_service_url()}/documents/internal/search-topic",
                headers=headers,
                json_body=topic_body,
                timeout=3.5,
            )
        else:
            r_top = await _de().http_json_with_status(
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
        elif _de().is_cross_db_fallback_allowed():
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
        batch_meta = await _de().http_post_json(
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
            doc_names_map.update(await asyncio.to_thread(_de()._doc_names_by_ids_sync, still_missing))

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
