# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Exam Studio & Question Bank Executor (`executors/exam_exec.py`):
- `exam.list` / `exam.inspect`: tra cứu đề thi đã lưu, câu hỏi, đáp án từ `exam-service` / `EXAM_DB`.
- `exam.generate`: dựng blueprint hoặc khởi chạy Bước 2 sinh đề trên Exam Studio.
- `exam.reviewAction`: duyệt/từ chối/chỉnh sửa câu hỏi Bước 3.
- `exam.export`: xuất Word/PDF/QTI/Bundle qua `exam-service /exams/export` hoặc `copilot_media.save_questions_docx_file`.
"""

from __future__ import annotations

import asyncio
import os
import re
import uuid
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

try:
    from ..error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
except (ImportError, ValueError):
    from src.quanta_v3.error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS

from .common import (
    AI_DB,
    DOCS_DB,
    _clean_alpha_tokens,
    build_internal_headers,
    can_access_document,
    db_query,
    document_service_url,
    escape_like,
    exam_service_url,
    get_system_feature_flags,
    has_backing_store,
    http_get_json,
    http_json_with_status,
    http_post_json,
    match_text_score,
    norm_result,
    parse_bool_arg,
    parse_bounded_int,
    rag_service_url,
    resolve_verified_user_profile,
)
from .exam_helpers import (
    inspect_exam_async,
    inspect_exam_sync,
    list_exams_sync,
    load_saved_exam_questions_async,
    load_saved_exam_questions_sync,
    load_workspace_and_chat_questions_async,
    load_workspace_and_chat_questions_sync,
    normalize_questions_for_export,
    write_bytes_sync,
)


_orig_exam_http_get = http_get_json


def _is_exam_http_get_patched() -> bool:
    return http_get_json is not _orig_exam_http_get


async def exec_exam_list(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    prof = await asyncio.to_thread(resolve_verified_user_profile, uid, email, ctx)
    scope = str(args.get("scope") or "exams").strip().lower()
    limit, lim_ok = parse_bounded_int(args.get("limit"), 20, min_val=1, max_val=50)
    if not lim_ok or limit is None:
        return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải là số nguyên từ 1 đến 50."})

    headers = build_internal_headers(uid, email, prof.get("role") or "lecturer", ctx)
    if scope != "exams":
        valid_scopes = ("audit_logs", "analytics", "bloom", "dashboard", "activities", "subjects")
        if scope not in valid_scopes:
            return norm_result(False, error=f"UNSUPPORTED_EXAM_LIST_SCOPE:{scope}")
        base = exam_service_url()
        if scope == "audit_logs":
            qid = str(args.get("question_id") or args.get("questionId") or "").strip()
            ep = f"/questions/{quote(qid, safe='')}/audit-logs" if qid else "/audit-logs/questions"
            qparams = None if qid else {k: v for k, v in (("limit", limit), ("action", str(args.get("action") or "").strip())) if v}
            res = await http_json_with_status("GET", f"{base}{ep}", headers=headers, params=qparams, timeout=3.5)
            if not res.get("ok"):
                return norm_result(False, item_id=qid, error=str(res.get("error") or "AUDIT_LOGS_UNAVAILABLE"))
            d = res.get("data")
            logs = d if isinstance(d, list) else (d.get("logs") or d.get("items") or [] if isinstance(d, dict) else [])
            return norm_result(True, item_id=qid, items=logs, extra={"auditLogs": logs, "count": len(logs), **(d if isinstance(d, dict) else {})})
        ep_map = {
            "analytics": ("/exams/analytics", None),
            "bloom": ("/analytics/bloom", {k: v for k, v in (("status", str(args.get("status") or "").strip()), ("document_id", str(args.get("document_id") or args.get("documentId") or "").strip()), ("chapter", str(args.get("chapter") or "").strip())) if v} or None),
            "dashboard": ("/analytics/dashboard", None),
            "activities": ("/activities", None),
            "subjects": ("/subjects", None),
        }
        ep, qparams = ep_map[scope]
        res = await http_json_with_status("GET", f"{base}{ep}", headers=headers, params=qparams, timeout=3.5)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or f"EXAM_{scope.upper()}_UNAVAILABLE"))
        d = res.get("data")
        items = d if isinstance(d, list) else ([d] if isinstance(d, dict) else [])
        return norm_result(True, items=items[:limit], extra={scope: d, "count": len(items)})

    exam_id = str(args.get("exam_id") or args.get("examId") or "").strip()
    keyword = str(args.get("keyword") or args.get("title") or "").strip()
    include_q = bool(args.get("include_questions") or args.get("_inspect") or exam_id)

    if include_q and (exam_id or keyword):
        res = await inspect_exam_async(prof, exam_id, keyword, limit, ctx, http_get_fn=http_get_json)
        if res.get("error"):
            return norm_result(False, error=str(res["error"]))
        ex_info = res["exam"]
        qs = res["questions"]
        return norm_result(
            True,
            item_id=str(ex_info.get("id") or exam_id),
            items=qs if qs else [ex_info],
            extra={"exam": ex_info, "answerKeys": res["answerKeys"], "otherMatches": res["otherMatches"]},
        )

    exam_list_params: Dict[str, Any] = {"limit": limit}
    if keyword:
        exam_list_params["keyword"] = keyword
    remote_err = ""
    if _is_exam_http_get_patched():
        remote = await http_get_json(f"{exam_service_url()}/exams", headers=headers, params=exam_list_params, timeout=2.0)
        remote_ok = isinstance(remote, list)
        remote_data = remote
    else:
        res_ex = await http_json_with_status("GET", f"{exam_service_url()}/exams", headers=headers, params=exam_list_params, timeout=2.0)
        remote_ok = bool(res_ex.get("ok")) and isinstance(res_ex.get("data"), list)
        remote_data = res_ex.get("data") if remote_ok else None
        remote_err = str(res_ex.get("error") or "SERVICE_UNAVAILABLE") if not remote_ok else ""
    if remote_ok and isinstance(remote_data, list):
        if keyword:
            scored = [
                (-match_text_score(keyword, f"{e.get('title', '')} {e.get('subject', '')}"), i, e)
                for i, e in enumerate(remote_data)
                if isinstance(e, dict) and match_text_score(keyword, f"{e.get('title', '')} {e.get('subject', '')}") > 0.0
            ]
            scored.sort(key=lambda x: (x[0], x[1]))
            exams = [x[2] for x in scored[:limit]]
        else:
            exams = [e for e in remote_data if isinstance(e, dict)][:limit]
    elif is_cross_db_fallback_allowed():
        exams = await asyncio.to_thread(list_exams_sync, prof, keyword, limit)
    else:
        return norm_result(False, error=remote_err or "SERVICE_UNAVAILABLE")

    first_id = str(exams[0].get("id") or "") if exams and isinstance(exams[0], dict) else ""
    recent_jobs: List[Dict[str, Any]] = []
    if not keyword:
        raw_jobs = await asyncio.to_thread(_fetch_recent_generation_jobs_sync, prof.get("user_id") or uid, 5)
        recent_jobs = await _enrich_recent_jobs_with_book_names_async(
            raw_jobs, uid, email, prof.get("role") or "lecturer", ctx
        )
    return norm_result(
        True,
        item_id=first_id,
        items=exams,
        extra={"count": len(exams), **({"recentGenerationJobs": recent_jobs} if recent_jobs else {})},
    )


def _normalize_exam_topic_query(raw: Any) -> str:
    """Chuẩn hóa `topicQuery` tường minh từ schema `exam.generate` (bỏ giá trị mặc định toàn bộ sách)."""
    text = str(raw or "").strip()
    if not text:
        return ""
    if text.lower() in ("toàn bộ giáo trình", "toan bo giao trinh", "toàn bộ", "toan bo", "all", "default"):
        return ""
    return " ".join(_clean_alpha_tokens(text)).strip()


async def _enrich_recent_jobs_with_book_names_async(
    jobs: List[Dict[str, Any]],
    uid: str,
    email: str,
    role: str,
    ctx: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Bổ sung tên giáo trình (`documentName`) cho `recentGenerationJobs` để AI không đọc mã ID thô (`tb-*`)."""
    if not jobs:
        return []
    wanted = {str(j.get("document_id") or "").strip() for j in jobs if isinstance(j, dict) and j.get("document_id")}
    name_map: Dict[str, str] = {}
    if wanted:
        headers = build_internal_headers(uid, email, role, ctx)
        my_raw, shared_raw = await asyncio.gather(
            http_get_json(f"{document_service_url()}/documents", headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "false"}, timeout=2.0),
            http_get_json(f"{document_service_url()}/documents", headers=headers, params={"scope": "shared", "limit": 250, "group_by_lineage": "false"}, timeout=2.0),
            return_exceptions=True,
        )
        for resp in (my_raw, shared_raw):
            rows = resp if isinstance(resp, list) else (resp.get("items") or resp.get("documents") if isinstance(resp, dict) else [])
            if isinstance(rows, list):
                for d in rows:
                    if isinstance(d, dict):
                        did = str(d.get("id") or "").strip()
                        dname = str(d.get("name") or "").strip()
                        if did and dname and did not in name_map:
                            name_map[did] = dname
        missing = [did for did in wanted if did not in name_map]
        if missing and is_cross_db_fallback_allowed():
            rows = await asyncio.to_thread(fallback_get_documents_by_ids, missing, columns="id, name", db_query_fn=db_query, require_store=False)
            for d in rows:
                did = str(d.get("id") or "").strip()
                dname = str(d.get("name") or "").strip()
                if did and dname:
                    name_map[did] = dname

    enriched: List[Dict[str, Any]] = []
    for j in jobs:
        if not isinstance(j, dict):
            continue
        row = dict(j)
        did = str(row.pop("document_id", "") or "").strip()
        if did and did in name_map:
            row["documentName"] = name_map[did]
        enriched.append({
            "id": row.get("id"),
            **({"documentName": row["documentName"]} if row.get("documentName") else {}),
            "totalRequested": row.get("total_requested"),
            "totalGenerated": row.get("total_generated"),
            "status": row.get("status"),
            "createdAt": row.get("created_at"),
        })
    return enriched


def _fetch_recent_generation_jobs_sync(uid: str, limit: int = 5) -> List[Dict[str, Any]]:
    if not uid or not has_backing_store(AI_DB):
        return []
    try:
        return db_query(
            AI_DB,
            "SELECT id, document_id, total_requested, total_generated, status, error_message, created_at "
            "FROM generation_jobs WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (uid, limit),
            search_path="ai,public",
        )
    except Exception:
        return []


def _text_matches_topic_tokens(raw_text: str, topic_norm: str, tokens: List[str]) -> bool:
    joined_norm = " ".join(_clean_alpha_tokens(raw_text))
    if not joined_norm or not tokens:
        return False
    if topic_norm in joined_norm:
        return True
    tok_hits = sum(1 for t in tokens if f" {t} " in f" {joined_norm} ")
    if len(tokens) >= 3:
        return tok_hits / len(tokens) >= 0.75
    return tok_hits == len(tokens)


def _topic_present_in_book_content_sync(book_id: str, topic_query: str) -> bool:
    """Fallback kiểm tra chủ đề qua mục lục chương hoặc đoạn trích chunks trong `DOCS_DB`."""
    if not book_id or not topic_query or not is_cross_db_fallback_allowed() or not has_backing_store(DOCS_DB):
        return False
    topic_norm = " ".join(_clean_alpha_tokens(topic_query))
    tokens = [t for t in topic_norm.split() if len(t) >= 2]
    if not tokens:
        return True
    try:
        ch_rows = fallback_doc_chapters(doc_id=book_id, limit=80, db_query_fn=db_query)
        for ch in ch_rows:
            if match_text_score(topic_norm, str(ch.get("title") or "")) >= 0.45:
                return True
        chunk_rows: List[Dict[str, Any]] = []
        raw_toks = [t for t in re.split(r"\s+", (topic_query or "").strip().lower()) if len(t) >= 2]
        for tok in list(dict.fromkeys(raw_toks + tokens))[:5]:
            pat = f"%{escape_like(tok)}%"
            matched_rows = fallback_query_doc_chunks(
                "SELECT chapter, text_snippet FROM document_chunks "
                "WHERE document_id = ? AND (LOWER(chapter) LIKE ? ESCAPE '!' OR LOWER(text_snippet) LIKE ? ESCAPE '!') LIMIT 40",
                (book_id, pat, pat),
                db_query_fn=db_query,
            )
            if matched_rows:
                chunk_rows.extend(matched_rows)
        if not chunk_rows:
            chunk_rows = fallback_query_doc_chunks(
                "SELECT chapter, text_snippet FROM document_chunks WHERE document_id = ? LIMIT 60",
                (book_id,),
                db_query_fn=db_query,
            )
        joined_raw = " ".join(
            f"{c.get('chapter') or ''} {c.get('text_snippet') or ''}" for c in chunk_rows
        )
        joined_norm = " ".join(_clean_alpha_tokens(joined_raw))
        if topic_norm in joined_norm:
            return True
        tok_hits = sum(1 for t in tokens if f" {t} " in f" {joined_norm} ")
        if len(tokens) >= 3 and tok_hits / len(tokens) >= 0.75:
            return True
        if len(tokens) == 2 and tok_hits == 2:
            return True
    except Exception:
        return False
    return False


def _reconcile_book_with_rows(
    accessible: List[Dict[str, Any]],
    book_id: str,
    book_name: str,
    topic_query: str,
    content_match: bool = False,
) -> Dict[str, Any]:
    if not accessible:
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    active_row = next((r for r in accessible if str(r.get("id") or "").strip() == book_id), None)
    if active_row:
        active_hay = f"{active_row.get('name') or ''} {active_row.get('subject') or ''}"
        if match_text_score(topic_query, active_hay) >= 0.45 or content_match:
            return {"ok": True, "bookId": book_id, "bookName": book_name or str(active_row.get("name") or "")}

    scored: List[tuple[float, int, Dict[str, Any]]] = []
    partial: List[tuple[int, int, Dict[str, Any]]] = []
    q_toks = [t for t in topic_query.split() if len(t) >= 2]
    for i, r in enumerate(accessible):
        hay = f"{r.get('name') or ''} {r.get('subject') or ''}"
        sc = match_text_score(topic_query, hay)
        if sc >= 0.55:
            scored.append((-sc, i, r))
        elif q_toks:
            hay_toks_list = _clean_alpha_tokens(hay)
            has_bigram_hit = False
            if len(q_toks) >= 2 and len(hay_toks_list) >= 2:
                hay_bigrams = {(hay_toks_list[j], hay_toks_list[j + 1]) for j in range(len(hay_toks_list) - 1)}
                has_bigram_hit = any((q_toks[j], q_toks[j + 1]) in hay_bigrams for j in range(len(q_toks) - 1))
            has_head_hit = bool(q_toks and hay_toks_list and len(q_toks[0]) >= 3 and q_toks[0] == hay_toks_list[0])
            if sc >= 0.35 or has_bigram_hit or has_head_hit:
                partial.append((-sc, i, r))
    if not scored:
        if len(q_toks) >= 2:
            partial.sort(key=lambda x: (x[0], x[1]))
            return {
                "ok": False,
                "error": "NO_BOOK_MATCHING_TOPIC",
                "topicQuery": topic_query,
                "activeBookName": book_name or (active_row.get("name") if active_row else ""),
                "candidates": [{"id": r.get("id"), "name": r.get("name")} for _, _, r in partial[:5]],
            }
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    scored.sort(key=lambda x: (x[0], x[1]))
    top_score = -scored[0][0]
    close_ties = [item[2] for item in scored if (-item[0]) >= top_score - 0.05]
    if len(close_ties) == 1 or (top_score >= 0.72 and len(close_ties) <= 2):
        best = scored[0][2]
        return {
            "ok": True,
            "bookId": str(best.get("id") or book_id),
            "bookName": str(best.get("name") or book_name),
            "switchedFromActive": str(best.get("id") or "") != book_id,
        }
    return {
        "ok": False,
        "error": "AMBIGUOUS_BOOK_FOR_TOPIC",
        "candidates": [{"id": r.get("id"), "name": r.get("name")} for r in close_ties[:5]],
    }


def _reconcile_book_against_topic_sync(
    book_id: str,
    book_name: str,
    topic_query: str,
    uid: str,
    email: str,
    used_active_book: bool = True,
    explicit_other_book: bool = False,
) -> Dict[str, Any]:
    if not topic_query or not is_cross_db_fallback_allowed() or not has_backing_store(DOCS_DB):
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    rows = fallback_list_documents(
        columns="id, user_id, name, subject, is_shared",
        limit=200,
        db_query_fn=db_query,
    )
    accessible = [r for r in rows if can_access_document(r, uid, email)]
    if not accessible:
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    active_row = next((r for r in accessible if str(r.get("id") or "").strip() == book_id), None)
    content_match = False
    if active_row and match_text_score(topic_query, f"{active_row.get('name') or ''} {active_row.get('subject') or ''}") < 0.45:
        content_match = _topic_present_in_book_content_sync(book_id, topic_query)
    return _reconcile_book_with_rows(accessible, book_id, book_name, topic_query, content_match=content_match)


async def _fetch_accessible_docs_http(uid: str, email: str, ctx: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    headers = build_internal_headers(uid, email, role, ctx)
    my_url = f"{document_service_url()}/documents"
    raw_my, raw_shared = await asyncio.gather(
        http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "false"}, timeout=2.5),
        http_get_json(my_url, headers=headers, params={"scope": "shared", "limit": 200, "group_by_lineage": "false"}, timeout=2.5),
    )

    def _unpack(p: Any) -> Optional[List[Dict[str, Any]]]:
        if isinstance(p, dict) and isinstance(p.get("documents"), list):
            return [d for d in p["documents"] if isinstance(d, dict)]
        if isinstance(p, list):
            return [d for d in p if isinstance(d, dict)]
        return None

    my_list = _unpack(raw_my)
    shared_list = _unpack(raw_shared)
    if my_list is None and shared_list is None:
        return None
    out: List[Dict[str, Any]] = []
    seen = set()
    for d in (my_list or []) + (shared_list or []):
        did = str(d.get("id") or "").strip()
        if did and did in seen:
            continue
        if did:
            seen.add(did)
        out.append(d)
    return out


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
    accessible = await _fetch_accessible_docs_http(uid, email, ctx)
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
                ch_resp = await http_get_json(f"{document_service_url()}/documents/{quote(book_id, safe='')}/chapters", headers=headers, timeout=2.0)
                if isinstance(ch_resp, dict):
                    for ch in (ch_resp.get("chapters") or []):
                        if isinstance(ch, dict) and match_text_score(topic_norm, str(ch.get("title") or "")) >= 0.45:
                            content_match = True
                            break
                if not content_match:
                    search_modes = ("all_words", "any_token") if len(tokens) >= 2 else ("any_token",)
                    for search_mode in search_modes:
                        st_resp = await http_post_json(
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
                    rag_resp = await http_post_json(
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
                st_all = await http_post_json(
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
    if not is_cross_db_fallback_allowed() or not has_backing_store(DOCS_DB):
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    rows = fallback_list_documents(
        columns="id, user_id, name, is_shared",
        limit=200,
        db_query_fn=db_query,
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
    accessible = await _fetch_accessible_docs_http(uid, email, ctx)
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
    return await asyncio.to_thread(_verify_accessible_book_sync, book_id, book_name, uid, email)


_SECTION_TYPE_ALIASES: Dict[str, str] = {
    "SINGLE_CHOICE": "SINGLE_CHOICE",
    "MCQ": "SINGLE_CHOICE",
    "MULTIPLE_CHOICE": "SINGLE_CHOICE",
    "SINGLE": "SINGLE_CHOICE",
    "MULTIPLE_RESPONSE": "MULTIPLE_RESPONSE",
    "MULTI_CHOICE": "MULTIPLE_RESPONSE",
    "MULTI_RESPONSE": "MULTIPLE_RESPONSE",
    "TRUE_FALSE_GROUP": "TRUE_FALSE_GROUP",
    "TRUE_FALSE": "TRUE_FALSE_GROUP",
    "TF": "TRUE_FALSE_GROUP",
    "GROUP_PASSAGE": "GROUP_PASSAGE",
    "PASSAGE": "GROUP_PASSAGE",
    "CLOZE": "GROUP_PASSAGE",
    "READING": "GROUP_PASSAGE",
    "SHORT_ANSWER": "SHORT_ANSWER",
    "SHORT": "SHORT_ANSWER",
    "FILL_BLANK": "SHORT_ANSWER",
    "MATCHING": "MATCHING",
    "MATCH": "MATCHING",
    "ESSAY": "ESSAY",
    "WRITTEN": "ESSAY",
}


def _normalize_exam_sections(raw_sections: Any) -> tuple[Optional[List[Dict[str, Any]]], int, Optional[str]]:
    if raw_sections is None or raw_sections == "":
        return None, 0, None
    if not isinstance(raw_sections, list):
        return None, 0, "INVALID_QUESTION_COUNT"
    out: List[Dict[str, Any]] = []
    total = 0
    for idx, sec in enumerate(raw_sections):
        if not isinstance(sec, dict):
            continue
        raw_qt = str(sec.get("questionType") or sec.get("question_type") or "SINGLE_CHOICE").strip().upper()
        norm_qt = _SECTION_TYPE_ALIASES.get(raw_qt, raw_qt)
        q_cnt, ok_cnt = parse_bounded_int(
            sec.get("totalQuestions") if sec.get("totalQuestions") is not None else sec.get("total_questions"),
            None,
            min_val=1,
            max_val=200,
        )
        if not ok_cnt or q_cnt is None:
            return None, 0, "INVALID_QUESTION_COUNT"
        total += q_cnt
        out.append({
            **sec,
            "order": sec.get("order") or (idx + 1),
            "questionType": norm_qt,
            "totalQuestions": q_cnt,
        })
    if total > 200:
        return None, total, "INVALID_QUESTION_COUNT"
    return (out if out else None), total, None


async def exec_exam_generate(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    mode = str(args.get("mode") or "ui_workflow").strip().lower()
    explicit_book_id = str(args.get("bookId") or args.get("documentId") or "").strip()
    explicit_book_name = str(args.get("bookName") or args.get("documentName") or "").strip()
    active_book_id = str(ctx.get("documentId") or ctx.get("activeBookId") or "").strip()
    active_book_name = str(ctx.get("documentName") or ctx.get("activeBookName") or "").strip()
    book_id = explicit_book_id or active_book_id
    book_name = explicit_book_name or (active_book_name if (not explicit_book_id or explicit_book_id == active_book_id) else "")

    if not book_id and not book_name:
        return norm_result(
            False,
            error="NO_ACTIVE_BOOK",
            extra={"hint": "Chưa xác định giáo trình nguồn. Thầy/Cô vui lòng chọn giáo trình từ thư viện trước khi lập ma trận hoặc sinh đề ạ."},
        )

    q_num: Optional[int] = None
    raw_q_arg = args.get("questionCount")
    if raw_q_arg is not None:
        q_num, q_ok = parse_bounded_int(raw_q_arg, None, min_val=1, max_val=200)
        if not q_ok or q_num is None:
            return norm_result(
                False,
                error="INVALID_QUESTION_COUNT",
                extra={"hint": "Số lượng câu hỏi phải là số nguyên dương từ 1 đến 200 câu."},
            )
    typed_vals: Dict[str, int] = {}
    for cnt_key in (
        "mcqCount", "essayCount", "trueFalseCount", "shortAnswerCount", "matchingCount",
        "mcq_count", "essay_count", "true_false_count", "short_answer_count", "matching_count",
    ):
        if args.get(cnt_key) is not None and args.get(cnt_key) != "":
            c_val, cnt_ok = parse_bounded_int(args.get(cnt_key), None, min_val=0, max_val=200)
            if not cnt_ok or c_val is None:
                return norm_result(
                    False,
                    error="INVALID_QUESTION_COUNT",
                    extra={"hint": f"Số câu thành phần `{cnt_key}` phải là số nguyên từ 0 đến 200."},
                )
            typed_vals[cnt_key] = c_val
    typed_sum_chk = (
        (typed_vals.get("mcqCount") if "mcqCount" in typed_vals else typed_vals.get("mcq_count", 0))
        + (typed_vals.get("essayCount") if "essayCount" in typed_vals else typed_vals.get("essay_count", 0))
        + (typed_vals.get("trueFalseCount") if "trueFalseCount" in typed_vals else typed_vals.get("true_false_count", 0))
        + (typed_vals.get("shortAnswerCount") if "shortAnswerCount" in typed_vals else typed_vals.get("short_answer_count", 0))
        + (typed_vals.get("matchingCount") if "matchingCount" in typed_vals else typed_vals.get("matching_count", 0))
    )
    has_explicit_mcq = ("mcqCount" in typed_vals) or ("mcq_count" in typed_vals)
    if typed_sum_chk > 200:
        return norm_result(
            False,
            error="INVALID_QUESTION_COUNT",
            extra={"hint": f"Tổng số câu thành phần ({typed_sum_chk}) vượt quá giới hạn tối đa 200 câu."},
        )
    norm_sections, sections_sum, sec_err = _normalize_exam_sections(args.get("sections"))
    if sec_err:
        return norm_result(
            False,
            error=sec_err,
            extra={"hint": "Số câu hỏi trong `sections` phải là số nguyên dương và tổng không vượt quá 200 câu."},
        )
    if q_num is not None:
        if sections_sum > 0 and sections_sum != q_num:
            return norm_result(
                False,
                error="QUESTION_COUNT_MISMATCH",
                extra={"hint": f"Tổng số câu trong các phần `sections` ({sections_sum}) không khớp với questionCount ({q_num})."},
            )
        if typed_sum_chk > 0 and (typed_sum_chk > q_num or (has_explicit_mcq and typed_sum_chk != q_num)):
            return norm_result(
                False,
                error="QUESTION_COUNT_MISMATCH",
                extra={"hint": f"Tổng số câu thành phần ({typed_sum_chk}) không khớp với questionCount ({q_num})."},
            )
    bloom_parts: Dict[str, int] = {}
    raw_bloom_arg = args.get("bloomRatio")
    has_bloom_input = False
    if isinstance(raw_bloom_arg, str) and raw_bloom_arg.strip():
        has_bloom_input = True
        b_tokens = [p.strip().rstrip("%") for p in re.split(r"[/,;|]+", raw_bloom_arg.strip()) if p.strip()]
        if len(b_tokens) != 4:
            return norm_result(
                False,
                error="INVALID_BLOOM_RATIO",
                extra={"hint": "Chuỗi `bloomRatio` phải gồm đúng 4 số nguyên (ví dụ `'30/40/20/10'`) có tổng bằng 100%."},
            )
        for b_key, raw_tok in zip(("know", "understand", "apply", "analyze"), b_tokens):
            b_val, b_ok = parse_bounded_int(raw_tok, None, min_val=0, max_val=100)
            if not b_ok or b_val is None:
                return norm_result(
                    False,
                    error="INVALID_BLOOM_RATIO",
                    extra={"hint": f"Tỷ lệ Bloom `{b_key}` phải là số nguyên từ 0 đến 100."},
                )
            bloom_parts[b_key] = b_val
    elif isinstance(raw_bloom_arg, dict) and raw_bloom_arg:
        has_bloom_input = True
        alias_map = {
            "know": ("know", "nhanBiet", "remember"),
            "understand": ("understand", "thongHieu"),
            "apply": ("apply", "vanDung"),
            "analyze": ("analyze", "phanTich"),
        }
        for b_key, aliases in alias_map.items():
            raw_v = next((raw_bloom_arg[a] for a in aliases if a in raw_bloom_arg and raw_bloom_arg[a] not in (None, "")), 0)
            b_val, b_ok = parse_bounded_int(raw_v, None, min_val=0, max_val=100)
            if not b_ok or b_val is None:
                return norm_result(
                    False,
                    error="INVALID_BLOOM_RATIO",
                    extra={"hint": f"Tỷ lệ Bloom `{b_key}` phải là số nguyên từ 0 đến 100."},
                )
            bloom_parts[b_key] = b_val

    for b_key in ("know", "understand", "apply", "analyze"):
        if args.get(b_key) is not None and args.get(b_key) != "":
            has_bloom_input = True
            b_val, b_ok = parse_bounded_int(args.get(b_key), None, min_val=0, max_val=100)
            if not b_ok or b_val is None:
                return norm_result(
                    False,
                    error="INVALID_BLOOM_RATIO",
                    extra={"hint": f"Tỷ lệ Bloom `{b_key}` phải là số nguyên từ 0 đến 100."},
                )
            bloom_parts[b_key] = b_val

    if has_bloom_input:
        norm_bloom = {k: int(bloom_parts.get(k, 0)) for k in ("know", "understand", "apply", "analyze")}
        total_b = sum(norm_bloom.values())
        if total_b != 100:
            return norm_result(
                False,
                error="INVALID_BLOOM_RATIO",
                extra={"hint": f"Tổng 4 mức Bloom (know + understand + apply + analyze) phải đúng bằng 100% (hiện đang là {total_b}%). Hãy truyền đủ cả 4 mức có tổng bằng 100%."},
            )
        bloom_parts = norm_bloom

    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    book_chk = await _verify_accessible_book_async(book_id, book_name, uid, email, ctx)
    if not book_chk.get("ok"):
        return norm_result(
            False,
            item_id=book_id,
            error=str(book_chk.get("error") or "DOCUMENT_NOT_FOUND"),
            extra={"hint": "Không tìm thấy giáo trình khớp trong thư viện. Thầy/Cô vui lòng kiểm tra lại danh sách giáo trình hiện có ạ."},
        )
    book_id = str(book_chk.get("bookId") or book_id)
    book_name = str(book_chk.get("bookName") or book_name)

    # Guard chống dính cứng activeBookId khác môn (dựa trên topicQuery sạch từ schema + xác thực nội dung từ doc.list/doc.searchRag)
    used_active_book = bool(active_book_id and book_id == active_book_id and (not explicit_book_name or explicit_book_name == active_book_name))
    cur_scr = str(ctx.get("currentScreen") or "").strip().lower()
    raw_chapter_in = str(args.get("chapterTitle") or args.get("chapter_title") or "").strip()
    raw_topic_in = str(args.get("topicQuery") or args.get("topic_query") or "").strip()
    if not raw_topic_in and raw_chapter_in and not active_book_id and cur_scr not in ("review", "bank"):
        raw_topic_in = raw_chapter_in
    topic_q = _normalize_exam_topic_query(raw_topic_in)
    clean_bname = re.sub(r"\.(?:pdf|docx?|pptx?|txt)\b", "", book_name or "", flags=re.IGNORECASE).strip()
    user_selected_id = str(ctx.get("_userSelectedBookId") or "").strip()
    verified_book_ids = {str(x).strip() for x in (ctx.get("_contentVerifiedBookIds") or []) if str(x).strip()}
    content_verified = bool(book_id and book_id in verified_book_ids)
    explicit_book_mentioned = bool(
        (user_selected_id and user_selected_id == book_id)
        or content_verified
        or (clean_bname and topic_q and match_text_score(clean_bname, topic_q) >= 0.55)
        or (clean_bname and _user_message and match_text_score(clean_bname, _user_message) >= 0.55)
    )
    if (used_active_book or not explicit_book_id or (topic_q and not explicit_book_mentioned)) and topic_q and not content_verified:
        explicit_other = bool(
            re.search(r"\b(?:môn|giáo\s*trình|sách|tài\s*liệu|cuốn)\b", _user_message or "", re.IGNORECASE)
            and not (active_book_name and any(t in _clean_alpha_tokens(active_book_name) for t in topic_q.split()))
        )
        topic_res = await _reconcile_book_against_topic_async(
            book_id,
            book_name,
            topic_q,
            uid,
            email,
            ctx,
            used_active_book=used_active_book,
            explicit_other_book=explicit_other,
            content_verified=content_verified,
            raw_topic_query=raw_topic_in,
        )
        if not topic_res.get("ok"):
            err_code = str(topic_res.get("error") or "AMBIGUOUS_BOOK_FOR_TOPIC")
            cands = topic_res.get("candidates") or []
            if err_code == "NO_BOOK_MATCHING_TOPIC":
                if cands:
                    cand_names = ", ".join(str(c.get("name") or "") for c in cands[:3] if c.get("name"))
                    hint_msg = (
                        "Chưa tìm thấy giáo trình trùng khớp hoàn toàn với chủ đề yêu cầu trong thư viện "
                        f"(khác với giáo trình đang mở). Các tài liệu gần nhất hiện có: {cand_names}. "
                        "Thầy/Cô vui lòng chọn hoặc nêu rõ tên giáo trình muốn dùng ạ."
                    )
                else:
                    hint_msg = (
                        "Không tìm thấy giáo trình nào trong thư viện hiện có phù hợp với chủ đề vừa nêu. "
                        "Thầy/Cô vui lòng tải lên đúng giáo trình hoặc chọn tên sách mong muốn ạ."
                    )
            else:
                hint_msg = (
                    "Tìm thấy nhiều giáo trình phù hợp chủ đề yêu cầu (khác với sách đang mở). "
                    "Thầy/Cô vui lòng nêu rõ tên giáo trình muốn dùng ạ."
                )
            return norm_result(
                False,
                error=err_code,
                extra={
                    "candidates": cands,
                    "hint": hint_msg,
                },
            )
        book_id = str(topic_res.get("bookId") or book_id)
        book_name = str(topic_res.get("bookName") or book_name)

    resolved_chapter = str(args.get("chapterTitle") or args.get("chapter") or "").strip()
    resolved_bloom_ratio = (
        {
            "know": bloom_parts.get("know", 0),
            "understand": bloom_parts.get("understand", 0),
            "apply": bloom_parts.get("apply", 0),
            "analyze": bloom_parts.get("analyze", 0),
        }
        if has_bloom_input
        else None
    )

    if mode == "blueprint":
        raw_total = q_num if q_num is not None else (sections_sum if sections_sum > 0 else (typed_sum_chk if typed_sum_chk > 0 else 20))
        norm_mcq_bp = typed_vals.get("mcqCount") if "mcqCount" in typed_vals else typed_vals.get("mcq_count")
        if norm_mcq_bp is None and sections_sum == 0 and typed_sum_chk == 0:
            norm_mcq_bp = int(raw_total)
        data = {
            "documentId": book_id,
            "documentName": book_name or "Giáo trình QuizGen AI",
            "chapter": resolved_chapter or "Toàn bộ giáo trình",
            "questionCount": int(raw_total),
            "bloomRatio": resolved_bloom_ratio if isinstance(resolved_bloom_ratio, dict) else {
                "know": bloom_parts.get("know", 30),
                "understand": bloom_parts.get("understand", 40),
                "apply": bloom_parts.get("apply", 20),
                "analyze": bloom_parts.get("analyze", 10),
            },
        }
        for bp_k, bp_v in (
            ("mcqCount", norm_mcq_bp),
            ("essayCount", typed_vals.get("essayCount") if "essayCount" in typed_vals else typed_vals.get("essay_count")),
            ("trueFalseCount", typed_vals.get("trueFalseCount") if "trueFalseCount" in typed_vals else typed_vals.get("true_false_count")),
            ("shortAnswerCount", typed_vals.get("shortAnswerCount") if "shortAnswerCount" in typed_vals else typed_vals.get("short_answer_count")),
            ("matchingCount", typed_vals.get("matchingCount") if "matchingCount" in typed_vals else typed_vals.get("matching_count")),
            ("sections", norm_sections),
            ("examStandard", args.get("examStandard") or args.get("exam_standard")),
            ("domain", args.get("domain")),
            ("pedagogicalPrompt", args.get("pedagogicalPrompt")),
        ):
            if bp_v is not None and bp_v != "":
                data[bp_k] = bp_v
        return norm_result(True, item_id=book_id, action={"type": "exam_blueprint", "data": data}, extra={"cardType": "exam_blueprint"})

    resolved_qcount = q_num if q_num is not None else (sections_sum if sections_sum > 0 else (typed_sum_chk if typed_sum_chk > 0 else None))
    resolved_mcq = typed_vals.get("mcqCount") if "mcqCount" in typed_vals else typed_vals.get("mcq_count")
    if resolved_mcq is None and resolved_qcount is not None and sections_sum == 0 and typed_sum_chk == 0:
        resolved_mcq = int(resolved_qcount)

    append_mode_arg = parse_bool_arg(args.get("appendMode") if "appendMode" in args else args.get("append_mode"), default=None)
    payload = {
        k: v
        for k, v in {
            "bookId": book_id,
            "bookName": book_name,
            "chapterTitle": resolved_chapter or None,
            "questionCount": resolved_qcount,
            "bloomRatio": resolved_bloom_ratio,
            "pedagogicalPrompt": args.get("pedagogicalPrompt"),
            "mcqCount": resolved_mcq,
            "essayCount": typed_vals.get("essayCount") if "essayCount" in typed_vals else typed_vals.get("essay_count"),
            "trueFalseCount": typed_vals.get("trueFalseCount") if "trueFalseCount" in typed_vals else typed_vals.get("true_false_count"),
            "shortAnswerCount": typed_vals.get("shortAnswerCount") if "shortAnswerCount" in typed_vals else typed_vals.get("short_answer_count"),
            "matchingCount": typed_vals.get("matchingCount") if "matchingCount" in typed_vals else typed_vals.get("matching_count"),
            "sections": norm_sections,
            "examStandard": args.get("examStandard") or args.get("exam_standard"),
            "domain": args.get("domain"),
            "appendMode": True if append_mode_arg is True else None,
        }.items()
        if v is not None and v != ""
    }
    v3_cmd = {
        "command": "exam.generate",
        "params": payload,
        "syncDomain": "exam",
        "deltaPayload": payload,
    }
    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "generate",
            "actionType": "exam_generation",
            "targetName": book_name or "Bước 2 Sinh đề",
            "intentSummary": f"Thiết lập và sinh đề thi từ {book_name or 'giáo trình đã chọn'}",
            "payload": payload,
            "v3Command": v3_cmd,
        },
    }
    return norm_result(
        True,
        item_id=book_id,
        action=action,
        extra={"v3_command": v3_cmd},
    )


_OPTION_QUESTION_TYPES = {"SINGLE_CHOICE", "MULTIPLE_RESPONSE", "GROUP_PASSAGE"}


def _normalize_question_patch_fields(patch_data: Dict[str, Any], *, for_bank_put: bool = False) -> Dict[str, Any]:
    """Chuẩn hóa patch câu hỏi khi đổi loại (ví dụ SINGLE_CHOICE <-> ESSAY) để xóa sạch trường cũ."""
    clean = {k: v for k, v in patch_data.items() if v is not None}
    if "questionText" in clean and "question" not in clean:
        clean["question"] = clean["questionText"]
    qtype = str(clean.get("questionType") or "").strip().upper()
    if qtype:
        clean["questionType"] = qtype
        if not clean.get("answerMode"):
            if qtype == "ESSAY":
                clean["answerMode"] = "WRITTEN"
            elif qtype in ("TRUE_FALSE_GROUP", "SHORT_ANSWER"):
                clean["answerMode"] = "OMR_2025"
            else:
                clean["answerMode"] = "MCQ_OMR"
        if qtype not in _OPTION_QUESTION_TYPES:
            if "options" not in clean:
                clean["options"] = []
            if "correctAnswerId" not in clean:
                clean["correctAnswerId"] = ""
            if for_bank_put and "correctAnswerIds" not in clean:
                clean["correctAnswerIds"] = []
        if for_bank_put:
            if qtype != "MULTIPLE_RESPONSE" and "correctAnswerIds" not in clean:
                clean["correctAnswerIds"] = []
            if qtype != "TRUE_FALSE_GROUP" and "statements" not in clean:
                clean["statements"] = []
            if qtype != "MATCHING" and "matchingPairs" not in clean:
                clean["matchingPairs"] = []
            if qtype != "SHORT_ANSWER" and "shortAnswer" not in clean:
                clean["shortAnswer"] = ""
            if qtype != "ESSAY":
                if "sampleAnswer" not in clean:
                    clean["sampleAnswer"] = ""
                if "essayRubric" not in clean:
                    clean["essayRubric"] = []
                if "answerLines" not in clean:
                    clean["answerLines"] = 0
    return clean


async def exec_exam_review_action(args: Dict[str, Any], _ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    rev_action = str(args.get("reviewAction") or "approve_all").strip()
    valid_actions = (
        "approve", "reject", "approve_all", "select_question", "proceed_to_bank",
        "patch_question", "delete_exam", "create_question", "delete_question", "generate_variants",
    )
    if rev_action not in valid_actions:
        return norm_result(False, error=f"INVALID_REVIEW_ACTION:{rev_action}")

    ctx_safe = _ctx or {}
    uid = str(ctx_safe.get("userId") or ctx_safe.get("userEmail") or "").strip()
    email = str(ctx_safe.get("userEmail") or "").strip().lower()
    role = str(ctx_safe.get("userRole") or ctx_safe.get("role") or "lecturer").strip().lower()
    target_scr = "bank" if str(args.get("targetScreen") or "").strip().lower() == "bank" else "review"
    headers = build_internal_headers(uid, email, role, ctx_safe)

    if rev_action == "delete_exam":
        ex_id = str(args.get("examId") or args.get("exam_id") or "").strip()
        if not ex_id:
            return norm_result(False, error="MISSING_EXAM_ID")
        res = await http_json_with_status("DELETE", f"{exam_service_url()}/exams/{quote(ex_id, safe='')}", headers=headers, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, item_id=ex_id, error=str(res.get("error") or "DELETE_EXAM_FAILED"))
        payload = {"reviewAction": "delete_exam", "examId": ex_id, "alreadyExecutedByBackend": True}
        v3_cmd = {"command": "exam.review", "targetScreen": "bank", "params": payload, "syncDomain": "qbank", "deltaPayload": {**payload, "deleted": True}}
        return norm_result(True, item_id=ex_id, action={"type": "virtual_hands", "data": {"targetScreen": "bank", "actionType": "v3_command", "intentSummary": f"Xóa đề thi {ex_id}", "payload": payload, "v3Command": v3_cmd}}, extra={"v3_command": v3_cmd})

    if rev_action == "create_question":
        qdata = dict(args.get("questionData") if isinstance(args.get("questionData"), dict) else (args.get("patch") if isinstance(args.get("patch"), dict) else {}))
        q_text = str(qdata.get("question") or qdata.get("question_text") or args.get("note") or "").strip()
        if not q_text:
            return norm_result(False, error="MISSING_QUESTION_TEXT")
        q_body: Dict[str, Any] = {
            **qdata,
            "question": q_text,
            "textbookName": qdata.get("textbookName") or args.get("subject") or args.get("title") or "Ngân hàng Giảng viên",
            "bloomLevel": qdata.get("bloomLevel") or "Thông hiểu",
            "options": qdata.get("options") or [],
            "status": qdata.get("status") or "approved",
        }
        res = await http_json_with_status("POST", f"{exam_service_url()}/questions", headers=headers, json_body=q_body, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or "CREATE_QUESTION_FAILED"))
        created_q = res.get("data") if isinstance(res.get("data"), dict) else q_body
        qid_new = str(created_q.get("id") or "")
        payload = {"reviewAction": "create_question", "questionId": qid_new, "question": created_q, "alreadyExecutedByBackend": True}
        v3_cmd = {"command": "exam.review", "targetScreen": "bank", "params": payload, "syncDomain": "qbank", "deltaPayload": payload}
        return norm_result(True, item_id=qid_new, items=[created_q], action={"type": "virtual_hands", "data": {"targetScreen": "bank", "actionType": "v3_command", "intentSummary": "Tạo câu hỏi mới vào Ngân hàng đề", "payload": payload, "v3Command": v3_cmd}}, extra={"question": created_q, "v3_command": v3_cmd})

    if rev_action == "generate_variants":
        ex_id = str(args.get("examId") or args.get("exam_id") or "").strip()
        code_cnt, c_ok = parse_bounded_int(args.get("codeCount") or args.get("examCodeCount"), 4, min_val=1, max_val=24)
        if not c_ok or code_cnt is None:
            return norm_result(False, error="INVALID_CODE_COUNT")
        ws_qs = list(ctx_safe.get("workspaceQuestions")) if isinstance(ctx_safe.get("workspaceQuestions"), list) else []
        if ex_id:
            prof = await asyncio.to_thread(resolve_verified_user_profile, uid, email, ctx_safe)
            loaded = await load_saved_exam_questions_async(prof, ex_id, str(args.get("title") or ""), False, ctx_safe, http_get_fn=http_get_json)
            ws_qs = loaded.get("questions") or ws_qs
        if not ws_qs:
            return norm_result(False, error="NO_QUESTIONS_FOR_VARIANTS")
        v_body = {"questions": normalize_questions_for_export(ws_qs), "examCodeCount": code_cnt, "shuffleQuestions": True, "shuffleOptions": True}
        res = await http_json_with_status("POST", f"{exam_service_url()}/generate-variants", headers=headers, json_body=v_body, timeout=6.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=ex_id, error=str(res.get("error") or "GENERATE_VARIANTS_FAILED"))
        vlist = list(res["data"].get("variants") or [])
        payload = {"reviewAction": "generate_variants", "examId": ex_id, "codeCount": code_cnt, "variantsCount": len(vlist), "alreadyExecutedByBackend": True}
        v3_cmd = {"command": "exam.review", "targetScreen": "bank", "params": payload, "syncDomain": "qbank", "deltaPayload": {**payload, "variants": vlist}}
        return norm_result(True, item_id=ex_id, items=vlist, action={"type": "virtual_hands", "data": {"targetScreen": "bank", "actionType": "v3_command", "intentSummary": f"Trộn {code_cnt} mã đề thi", "payload": payload, "v3Command": v3_cmd}}, extra={"variants": vlist, "v3_command": v3_cmd})

    q_idx: Optional[int] = None
    if args.get("questionIndex") is not None:
        q_idx, q_idx_ok = parse_bounded_int(args.get("questionIndex"), None, min_val=1, max_val=500)
        if not q_idx_ok or q_idx is None:
            return norm_result(
                False,
                error="INVALID_QUESTION_INDEX",
                extra={"hint": "Số thứ tự câu hỏi (`questionIndex`) phải là số nguyên dương từ 1 trở lên."},
            )
    if rev_action in ("approve", "reject", "select_question", "patch_question", "delete_question"):
        qid_chk = str(args.get("questionId") or "").strip()
        if not qid_chk and q_idx is None:
            return norm_result(False, error="MISSING_QUESTION_ID")

    loaded_pool: List[Any] = list(ctx_safe.get("workspaceQuestions")) if isinstance(ctx_safe.get("workspaceQuestions"), list) else []
    if target_scr != "bank" and not ctx_safe.get("_hasEarlierExamGen"):
        ui_s3 = ((ctx_safe.get("uiSnapshot") or {}).get("step3_review") or {}) if isinstance(ctx_safe.get("uiSnapshot"), dict) else {}
        explicit_s3 = ctx_safe.get("step3QuestionsCount") if ctx_safe.get("step3QuestionsCount") is not None else ui_s3.get("totalQuestions")
        ws_qs = loaded_pool if loaded_pool else None
        if explicit_s3 is not None:
            s3_parsed, _ = parse_bounded_int(explicit_s3, 0, min_val=0, clamp=True)
            if int(s3_parsed or 0) <= 0 and not ws_qs:
                return norm_result(False, error="NO_QUESTIONS_IN_REVIEW")
        uid_s3 = str(ctx_safe.get("userId") or ctx_safe.get("userEmail") or "").strip()
        if explicit_s3 is None and not ws_qs and not uid_s3 and rev_action in ("approve_all", "proceed_to_bank"):
            return norm_result(False, error="NO_QUESTIONS_IN_REVIEW")
        if uid_s3 and explicit_s3 is None and not ws_qs and rev_action != "delete_question":
            email_s3 = str(ctx_safe.get("userEmail") or "").strip().lower()
            prof = await asyncio.to_thread(resolve_verified_user_profile, uid_s3, email_s3, ctx_safe)
            bundle = await load_workspace_and_chat_questions_async(prof, uid_s3, email_s3, "", ctx_safe, http_get_fn=http_get_json)
            loaded_pool = bundle["ws_qs"] or []
            if not bundle["ws_qs"]:
                return norm_result(False, error="NO_QUESTIONS_IN_REVIEW")

    if rev_action == "delete_question":
        qid_del = str(args.get("questionId") or "").strip()
        if not qid_del and q_idx is not None and 0 <= q_idx - 1 < len(loaded_pool) and isinstance(loaded_pool[q_idx - 1], dict):
            qid_del = str(loaded_pool[q_idx - 1].get("id") or "").strip()
        if not qid_del:
            return norm_result(False, error="MISSING_QUESTION_ID")
        st_body = {"status": "rejected", "lecturerId": uid or "lecturer", "reason": str(args.get("note") or args.get("reason") or "Xóa/loại bỏ câu hỏi theo yêu cầu").strip()}
        res_del = await http_json_with_status("PATCH", f"{exam_service_url()}/questions/{quote(qid_del, safe='')}/status", headers=headers, json_body=st_body, timeout=5.0)
        if not res_del.get("ok"):
            return norm_result(False, item_id=qid_del, error=str(res_del.get("error") or "DELETE_QUESTION_FAILED"))
        sync_dom = "qbank" if target_scr == "bank" else "exam"
        payload = {"reviewAction": "delete_question", "questionId": qid_del, "alreadyExecutedByBackend": True}
        v3_cmd = {"command": "exam.review", "targetScreen": target_scr, "params": payload, "syncDomain": sync_dom, "deltaPayload": {**payload, "deleted": True}}
        return norm_result(True, item_id=qid_del, action={"type": "virtual_hands", "data": {"targetScreen": target_scr, "actionType": "v3_command", "intentSummary": f"Xóa/từ chối câu hỏi {qid_del}", "payload": payload, "v3Command": v3_cmd}}, extra={"v3_command": v3_cmd})

    if rev_action == "patch_question":
        qid = str(args.get("questionId") or "").strip()
        if not qid and q_idx is not None:
            if 0 <= q_idx - 1 < len(loaded_pool) and isinstance(loaded_pool[q_idx - 1], dict):
                qid = str(loaded_pool[q_idx - 1].get("id") or "").strip()
        if not qid and q_idx is None:
            return norm_result(False, error="MISSING_QUESTION_ID")
        patch_data = args.get("patch") if isinstance(args.get("patch"), dict) else {}
        clean_patch = _normalize_question_patch_fields(patch_data, for_bank_put=(target_scr == "bank"))
        if not clean_patch:
            return norm_result(
                False,
                error="MISSING_PATCH_FIELDS",
                extra={"hint": "Thiếu nội dung trường cần chỉnh sửa trong `patch`."},
            )
        auto_exec_parsed = parse_bool_arg(args.get("autoExecute"), default=False)
        persisted_bank = False
        if target_scr == "bank" and qid:
            put_body = {**clean_patch, "lecturerId": uid or "lecturer", "editReason": str(args.get("note") or "Cập nhật câu hỏi từ Quanta").strip()}
            res_put = await http_json_with_status("PUT", f"{exam_service_url()}/questions/{quote(qid, safe='')}", headers=headers, json_body=put_body, timeout=5.0)
            if not res_put.get("ok"):
                return norm_result(False, item_id=qid, error=str(res_put.get("error") or "PATCH_QUESTION_FAILED"))
            persisted_bank = True
        data = {
            "questionId": qid or f"idx-{q_idx}",
            **({"questionIndex": q_idx} if q_idx is not None else {}),
            "diffSummary": str(args.get("note") or "Tinh chỉnh câu hỏi theo yêu cầu"),
            "autoExecute": bool(auto_exec_parsed or persisted_bank),
            "patch": clean_patch,
            **({"alreadyExecutedByBackend": True} if persisted_bank else {}),
        }
        sync_dom = "qbank" if target_scr == "bank" else "exam"
        return norm_result(
            True,
            item_id=qid,
            action={"type": "patch_question", "data": data},
            extra={
                "v3_command": {
                    "command": "exam.review",
                    "targetScreen": target_scr,
                    "params": {"reviewAction": "patch_question", **data},
                    "syncDomain": sync_dom,
                    "deltaPayload": data,
                }
            },
        )

    payload = {
        k: v
        for k, v in {
            "reviewAction": rev_action,
            "questionId": args.get("questionId"),
            "questionIndex": args.get("questionIndex"),
            "note": args.get("note"),
        }.items()
        if v is not None and v != ""
    }
    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "review",
            "actionType": "review_workspace_action",
            "intentSummary": f"Thực hiện thao tác duyệt đề ({rev_action}) tại Bước 3",
            "payload": payload,
        },
    }
    return norm_result(
        True,
        item_id=str(args.get("questionId") or ""),
        action=action,
        extra={
            "v3_command": {
                "command": "exam.review",
                "params": payload,
                "syncDomain": "exam",
                "deltaPayload": payload,
            }
        },
    )


async def exec_exam_export(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    bank_action = str(args.get("bankAction") or args.get("bank_action") or "").strip().lower()
    fmt = str(args.get("format") or ("save" if bank_action == "save" else "docx")).strip().lower()
    if fmt == "zip":
        fmt = "qti"
    if bank_action == "save":
        fmt = "save"
    if fmt not in SUPPORTED_EXAM_EXPORT_FORMATS:
        return norm_result(
            False,
            error=f"UNSUPPORTED_EXPORT_FORMAT:{fmt}",
            extra={"hint": f"Định dạng '{fmt}' không hợp lệ. Chỉ hỗ trợ: {', '.join(SUPPORTED_EXAM_EXPORT_FORMATS)}."},
        )
    if fmt == "save":
        uid_sv = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
        email_sv = str(ctx.get("userEmail") or "").strip().lower()
        exam_id_sv = str(args.get("examId") or args.get("exam_id") or "").strip()
        prof_sv = await asyncio.to_thread(resolve_verified_user_profile, uid_sv, email_sv, ctx)
        raw_arg_qs = args.get("questions") if isinstance(args.get("questions"), list) else []
        if raw_arg_qs:
            qs_sv = normalize_questions_for_export(raw_arg_qs)
            ws_meta_sv: Dict[str, Any] = {}
            title_sv = str(args.get("examTitle") or args.get("title") or ctx.get("examTitle") or "Đề thi trắc nghiệm").strip()
        else:
            bundle_sv = await load_workspace_and_chat_questions_async(prof_sv, uid_sv, email_sv, exam_id_sv, ctx, http_get_fn=http_get_json)
            ws_meta_sv = bundle_sv.get("ws_meta") if isinstance(bundle_sv.get("ws_meta"), dict) else {}
            picked_qs = (
                bundle_sv.get("ws_qs")
                or bundle_sv.get("exam_db_qs")
                or bundle_sv.get("job_qs")
                or bundle_sv.get("chat_qs")
                or []
            )
            qs_sv = normalize_questions_for_export(picked_qs)
            title_sv = str(
                args.get("examTitle")
                or args.get("title")
                or bundle_sv.get("title")
                or ws_meta_sv.get("examTitle")
                or ctx.get("examTitle")
                or ctx.get("documentName")
                or "Đề thi trắc nghiệm"
            ).strip()
        if not qs_sv:
            return norm_result(
                False,
                error="NO_QUESTIONS_TO_SAVE",
                extra={"hint": "Chưa có câu hỏi nào trong phiên làm việc để lưu thành đề thi. Thầy/Cô vui lòng tạo hoặc mở bộ câu hỏi trước ạ."},
            )
        new_eid_req = exam_id_sv or f"exam-{uuid.uuid4().hex[:8]}"
        code_cnt_sv = int(parse_bounded_int(args.get("codeCount") or args.get("examCodeCount"), 4, min_val=1, max_val=24, clamp=True)[0] or 4)
        codes_sv = [str(101 + i) for i in range(code_cnt_sv)]
        save_payload = {
            "id": new_eid_req,
            "userId": uid_sv,
            "user_id": uid_sv,
            "userEmail": email_sv,
            "title": title_sv,
            "subject": str(args.get("subject") or ws_meta_sv.get("subjectName") or ctx.get("documentName") or "Chưa đặt tên học phần"),
            "faculty": str(args.get("facultyName") or ws_meta_sv.get("facultyName") or prof_sv.get("faculty") or "Khoa Công nghệ Thông tin"),
            "university": str(args.get("universityName") or ws_meta_sv.get("universityName") or prof_sv.get("university") or "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM"),
            "durationMinutes": int(parse_bounded_int(args.get("duration") or ws_meta_sv.get("examDuration"), 60, min_val=1, max_val=600, clamp=True)[0] or 60),
            "examCodes": codes_sv,
            "selectedQuestionIds": [str(q.get("id") or f"q-{i+1}") for i, q in enumerate(qs_sv) if isinstance(q, dict)],
            "format": "docx",
            "questions": qs_sv,
        }
        headers_sv = build_internal_headers(uid_sv, email_sv, prof_sv.get("role") or "lecturer", ctx)
        res_sv = await http_json_with_status("POST", f"{exam_service_url()}/exams/save", headers=headers_sv, json_body=save_payload, timeout=10.0)
        if not res_sv.get("ok"):
            return norm_result(
                False,
                error=str(res_sv.get("error") or "SAVE_EXAM_FAILED"),
                extra={"hint": "Chưa lưu được đề thi vào Kho Đề thi chính thức. Thầy/Cô vui lòng thử lại sau ít giây ạ."},
            )
        rdata_sv = res_sv.get("data") if isinstance(res_sv.get("data"), dict) else {}
        saved_exam_obj = rdata_sv.get("exam") if isinstance(rdata_sv.get("exam"), dict) else {}
        new_exam_id = str(rdata_sv.get("id") or rdata_sv.get("exam_id") or saved_exam_obj.get("id") or new_eid_req).strip()
        save_delta = {
            "examId": new_exam_id,
            "examTitle": title_sv,
            "format": "save",
            "bankAction": "save",
            "questionCount": len(qs_sv),
            "alreadyExecutedByBackend": True,
        }
        return norm_result(
            True,
            item_id=new_exam_id,
            action={"type": "save_exam", "data": save_delta},
            extra={
                "examId": new_exam_id,
                "examTitle": title_sv,
                "questionCount": len(qs_sv),
                "format": "save",
                "bankAction": "save",
                "v3_command": {
                    "command": "exam.export",
                    "params": {
                        "bankAction": "save",
                        "format": "save",
                        "examId": new_exam_id,
                        "examTitle": title_sv,
                        "questionCount": len(qs_sv),
                        "alreadyExecutedByBackend": True,
                    },
                    "syncDomain": "qbank",
                    "deltaPayload": save_delta,
                },
            },
        )
    raw_duration = args.get("duration") if args.get("duration") is not None else args.get("durationMinutes")
    if raw_duration is not None and raw_duration != "":
        dur_val, dur_ok = parse_bounded_int(raw_duration, None, min_val=1, max_val=600)
        if not dur_ok or dur_val is None:
            return norm_result(
                False,
                error="INVALID_EXPORT_DURATION",
                extra={"hint": "Thời lượng làm bài phải là số nguyên từ 1 đến 600 phút."},
            )
    else:
        dur_val = None
    raw_code_cnt = args.get("codeCount") if args.get("codeCount") is not None else args.get("examCodeCount")
    if raw_code_cnt is not None and raw_code_cnt != "":
        code_cnt_val, code_ok = parse_bounded_int(raw_code_cnt, None, min_val=1, max_val=24)
        if not code_ok or code_cnt_val is None:
            return norm_result(
                False,
                error="INVALID_CODE_COUNT",
                extra={"hint": "Số mã đề trộn phải là số nguyên từ 1 đến 24."},
            )
    else:
        code_cnt_val = None
    exam_id = str(args.get("examId") or args.get("exam_id") or "").strip()
    exam_title = str(args.get("examTitle") or args.get("title") or "").strip()
    via_ui = bool(parse_bool_arg(args.get("viaUi"), default=False)) or fmt == "print"

    if fmt in ("qti", "zip") and str(ctx.get("userRole") or "").lower() != "admin":
        flags = await asyncio.to_thread(get_system_feature_flags, ctx)
        if flags.get("qti_export_enabled") is False:
            return norm_result(False, error="MODULE_IN_MAINTENANCE:qti_export")

    if via_ui and not ctx.get("_hasEarlierExamGen"):
        ui_snap = ctx.get("uiSnapshot") if isinstance(ctx.get("uiSnapshot"), dict) else {}
        ui_s3 = ui_snap.get("step3_review") if isinstance(ui_snap.get("step3_review"), dict) else {}
        ui_s4 = ui_snap.get("step4_bank") if isinstance(ui_snap.get("step4_bank"), dict) else {}
        ctx_ws = ctx.get("workspaceQuestions") if isinstance(ctx.get("workspaceQuestions"), list) else []
        raw_s3 = ctx.get("step3QuestionsCount") if ctx.get("step3QuestionsCount") is not None else ui_s3.get("totalQuestions")
        raw_s4 = ctx.get("step4QuestionsCount") if ctx.get("step4QuestionsCount") is not None else ui_s4.get("totalQuestions")
        s3_cnt = int(parse_bounded_int(raw_s3, 0, min_val=0, clamp=True)[0] or 0)
        s4_cnt = int(parse_bounded_int(raw_s4, 0, min_val=0, clamp=True)[0] or 0)
        uid_chk = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
        email_chk = str(ctx.get("userEmail") or "").strip().lower()
        has_user_or_counts = bool(uid_chk or email_chk or raw_s3 is not None or raw_s4 is not None)
        if has_user_or_counts and not ctx_ws and s4_cnt == 0 and not (args.get("questions") if isinstance(args.get("questions"), list) else []):
            if uid_chk or email_chk or exam_id or exam_title:
                prof_chk = await asyncio.to_thread(resolve_verified_user_profile, uid_chk, email_chk, ctx)
                bundle_chk = await load_workspace_and_chat_questions_async(prof_chk, uid_chk, email_chk, exam_id, ctx, http_get_fn=http_get_json)
                approved_ws_qs = [
                    q for q in (bundle_chk.get("ws_qs") or [])
                    if isinstance(q, dict)
                    and str(q.get("status") or "").strip().lower() in ("", "approved")
                    and q.get("approved") is not False
                ]
                has_any_qs = bool(bundle_chk["exam_db_qs"] or approved_ws_qs)
                if not has_any_qs and exam_title and not exam_id:
                    saved_match = await load_saved_exam_questions_async(prof_chk, "", exam_title, False, ctx, http_get_fn=http_get_json)
                    has_any_qs = bool(saved_match.get("questions"))
                if not has_any_qs:
                    return norm_result(
                        False,
                        item_id=exam_id,
                        error="NO_QUESTIONS_TO_EXPORT",
                        extra={"hint": "Hiện chưa có đề thi đã lưu hoặc câu hỏi đã duyệt ở Bước 4 Ngân hàng Đề để xuất. Nếu đang có câu hỏi ở Bước 3 Duyệt đề, Thầy/Cô hãy duyệt và chuyển sang Bước 4 trước ạ."},
                    )
            else:
                return norm_result(
                    False,
                    item_id=exam_id,
                    error="NO_QUESTIONS_TO_EXPORT",
                    extra={"hint": "Hiện chưa có câu hỏi nào ở Bước 4 Ngân hàng Đề để xuất đề."},
                )

    export_overrides = {
        k: v
        for k, v in {
            "universityName": args.get("universityName") or args.get("university"),
            "facultyName": args.get("facultyName") or args.get("faculty"),
            "subject": args.get("subject") or args.get("subjectName"),
            "duration": dur_val,
            "codeCount": code_cnt_val,
            "includeAnswerKey": parse_bool_arg(args.get("includeAnswerKey") if args.get("includeAnswerKey") is not None else args.get("include_answer_key"), None),
            "includeExplanation": parse_bool_arg(args.get("includeExplanation") if args.get("includeExplanation") is not None else args.get("include_explanation"), None),
            "includeOmrSheet": parse_bool_arg(args.get("includeOmrSheet") if args.get("includeOmrSheet") is not None else args.get("include_omr_sheet"), None),
            "omrMode": str(args.get("omrMode") or args.get("omr_mode") or "").strip().lower() or None,
            "examStandard": args.get("examStandard") or args.get("exam_standard"),
            "partScope": args.get("partScope") or args.get("exportPartScope"),
        }.items()
        if v is not None and v != ""
    }

    if via_ui:
        payload = {"bankAction": "export", "examId": exam_id, "examTitle": exam_title, "format": fmt, **export_overrides}
        action = {
            "type": "virtual_hands",
            "data": {
                "targetScreen": "bank",
                "actionType": "manage_question_bank",
                "intentSummary": (
                    "Mở hộp thoại in đề thi trực tiếp tại Bước 4"
                    if fmt == "print"
                    else f"Xuất đề thi ra định dạng {fmt.upper()} tại Bước 4"
                ),
                "payload": payload,
            },
        }
        return norm_result(
            True,
            item_id=exam_id,
            action=action,
            extra={
                "v3_command": {
                    "command": "exam.export",
                    "params": payload,
                    "syncDomain": "qbank",
                    "deltaPayload": payload,
                }
            },
        )

    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    prof = await asyncio.to_thread(resolve_verified_user_profile, uid, email, ctx)
    bundle = await load_workspace_and_chat_questions_async(prof, uid, email, exam_id, ctx, http_get_fn=http_get_json)

    ws_meta = dict(ctx.get("workspaceExamMeta") or bundle["ws_meta"] or {})
    ctx_ws = ctx.get("workspaceQuestions") if isinstance(ctx.get("workspaceQuestions"), list) else []
    ws_qs = ctx_ws or bundle["ws_qs"]
    qs: List[Any] = list(args.get("questions") or []) if isinstance(args.get("questions"), list) else []

    if bundle["exam_db_qs"]:
        qs = bundle["exam_db_qs"]
    elif exam_title and not exam_id:
        saved_match = await load_saved_exam_questions_async(prof, "", exam_title, False, ctx, http_get_fn=http_get_json)
        if saved_match.get("questions"):
            qs = saved_match["questions"]
            if not ws_meta and saved_match.get("meta"):
                ws_meta = saved_match["meta"]
        elif ws_qs and (bool(args.get("useWorkspace", True)) or not qs):
            qs = ws_qs
    elif ws_qs and (bool(args.get("useWorkspace", True)) or not qs):
        qs = ws_qs

    qs = normalize_questions_for_export(qs)
    if not qs:
        return norm_result(False, item_id=exam_id, error="NO_QUESTIONS_TO_EXPORT")

    title = exam_title or str(ws_meta.get("examTitle") or "Đề thi QuizGen AI")
    export_meta: Dict[str, Any] | None = None
    http_err_status: Optional[int] = None
    http_err_detail = ""
    try:
        headers = build_internal_headers(uid, email, prof.get("role") or "lecturer", ctx)
        headers["Content-Type"] = "application/json"
        export_config: Dict[str, Any] = {}
        if "examStandard" in export_overrides:
            export_config["examStandard"] = str(export_overrides["examStandard"])
        if "partScope" in export_overrides:
            export_config["exportPartScope"] = str(export_overrides["partScope"])
        if "omrMode" in export_overrides:
            export_config["omrMode"] = str(export_overrides["omrMode"])
        export_payload = {
            "examTitle": title,
            "title": title,
            "subjectName": str(export_overrides.get("subject") or ws_meta.get("subjectName") or ctx.get("documentName") or "Đề thi trắc nghiệm"),
            "subject": str(export_overrides.get("subject") or ws_meta.get("subjectName") or ctx.get("documentName") or "Đề thi trắc nghiệm"),
            "format": fmt,
            "questions": qs,
            "universityName": str(export_overrides.get("universityName") or ws_meta.get("universityName") or prof.get("university") or "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM"),
            "facultyName": str(export_overrides.get("facultyName") or ws_meta.get("facultyName") or prof.get("faculty") or "Khoa Công nghệ Thông tin"),
            "durationMinutes": int(export_overrides.get("duration") or ws_meta.get("examDuration") or 60),
            "examCode": str(args.get("exam_code") or ws_meta.get("activeExamCode") or "101"),
            "includeAnswerKey": bool(export_overrides["includeAnswerKey"]) if "includeAnswerKey" in export_overrides else True,
            "includeExplanation": bool(export_overrides["includeExplanation"]) if "includeExplanation" in export_overrides else False,
            "includeOmrSheet": bool(export_overrides["includeOmrSheet"]) if "includeOmrSheet" in export_overrides else bool(ws_meta.get("includeOmrDefault", True)),
            **({"omrMode": str(export_overrides["omrMode"])} if "omrMode" in export_overrides else {}),
            **({"config": export_config} if export_config else {}),
            **({"examCodeCount": int(export_overrides["codeCount"])} if "codeCount" in export_overrides else {}),
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(f"{exam_service_url()}/exams/export", json=export_payload, headers=headers)
            if resp.status_code == 200 and resp.content:
                disp = resp.headers.get("content-disposition", "")
                file_name = disp.split("filename=")[-1].strip('"\' ') if "filename=" in disp else ""
                if not file_name:
                    ext = ".pdf" if fmt in ("pdf", "omr") else (".zip" if fmt in ("qti", "zip", "bundle") else ".docx")
                    file_name = f"{slugify_vietnamese_filename(title)}{ext}"
                disk_name = f"{uuid.uuid4().hex[:12]}_{file_name}"
                await asyncio.to_thread(write_bytes_sync, os.path.join(CHAT_EXPORTS_DIR, disk_name), resp.content)
                export_meta = {
                    "fileName": file_name,
                    "diskName": disk_name,
                    "sizeBytes": len(resp.content),
                    "downloadUrl": f"/api/v1/ai/chat/exports/{disk_name}",
                    "questionCount": len(qs),
                    "format": fmt,
                    "source": "exam_service",
                }
            elif resp.status_code >= 400:
                http_err_status = resp.status_code
                try:
                    err_j = resp.json()
                    if isinstance(err_j, dict):
                        http_err_detail = str(err_j.get("detail") or err_j.get("error") or "")
                except Exception:
                    http_err_detail = ""
    except Exception:
        export_meta = None

    if not export_meta:
        if http_err_status is not None and 400 <= http_err_status < 500:
            return norm_result(
                False,
                item_id=exam_id,
                error=f"EXAM_EXPORT_FAILED:{http_err_status}",
                extra={"hint": http_err_detail or f"Máy chủ xuất đề từ chối yêu cầu ({http_err_status})."},
            )
        if fmt != "docx":
            return norm_result(
                False,
                item_id=exam_id,
                error=f"EXAM_EXPORT_UNAVAILABLE:{fmt}",
                extra={"hint": f"Không thể xuất định dạng {fmt.upper()} do dịch vụ xuất đề hiện không khả dụng."},
            )
        export_meta = await asyncio.to_thread(save_questions_docx_file, title, qs)
        export_meta["source"] = "local_fallback"
        export_meta["format"] = "docx"

    action_data = {
        "title": title,
        "fileName": export_meta["fileName"],
        "downloadUrl": export_meta["downloadUrl"],
        "questionCount": export_meta["questionCount"],
        "questions": qs,
        "format": export_meta.get("format", "docx"),
        "source": export_meta.get("source", "exam_service"),
    }
    export_delta = {
        "examId": exam_id,
        "examTitle": title,
        "format": export_meta.get("format", fmt),
        "downloadUrl": export_meta.get("downloadUrl") or "",
        "fileName": export_meta.get("fileName") or "",
        "questionCount": export_meta.get("questionCount") or len(qs),
    }
    return norm_result(
        True,
        item_id=exam_id,
        url=str(export_meta.get("downloadUrl") or ""),
        action={"type": "export_docx", "data": action_data},
        extra={
            **export_meta,
            "v3_command": {
                "command": "exam.export",
                "params": {"examId": exam_id, "examTitle": title, "format": fmt, "downloadUrl": export_meta.get("downloadUrl")},
                "syncDomain": "qbank",
                "deltaPayload": export_delta,
            },
        },
    )


__all__ = [
    "exec_exam_export",
    "exec_exam_generate",
    "exec_exam_list",
    "exec_exam_review_action",
    "load_saved_exam_questions_sync",
    "normalize_questions_for_export",
]
