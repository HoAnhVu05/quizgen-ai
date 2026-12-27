# -*- coding: utf-8 -*-
"""Exam list, job enrichment, and topic sync helpers."""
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


_EE_FACADE_MOD = None

def _ee():
    if _EE_FACADE_MOD is not None:
        return _EE_FACADE_MOD
    from . import exam_exec as _m
    return _m


def _is_exam_http_get_patched() -> bool:
    return _ee().http_get_json is not _ee()._orig_exam_http_get


async def exec_exam_list(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    prof = await asyncio.to_thread(_ee().resolve_verified_user_profile, uid, email, ctx)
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
            res = await _ee().http_json_with_status("GET", f"{base}{ep}", headers=headers, params=qparams, timeout=3.5)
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
        res = await _ee().http_json_with_status("GET", f"{base}{ep}", headers=headers, params=qparams, timeout=3.5)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or f"EXAM_{scope.upper()}_UNAVAILABLE"))
        d = res.get("data")
        items = d if isinstance(d, list) else ([d] if isinstance(d, dict) else [])
        return norm_result(True, items=items[:limit], extra={scope: d, "count": len(items)})

    exam_id = str(args.get("exam_id") or args.get("examId") or "").strip()
    keyword = str(args.get("keyword") or args.get("title") or "").strip()
    include_q = bool(args.get("include_questions") or args.get("_inspect") or exam_id)

    if include_q and (exam_id or keyword):
        res = await inspect_exam_async(prof, exam_id, keyword, limit, ctx, http_get_fn=_ee().http_get_json)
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
        remote = await _ee().http_get_json(f"{exam_service_url()}/exams", headers=headers, params=exam_list_params, timeout=2.0)
        remote_ok = isinstance(remote, list)
        remote_data = remote
    else:
        res_ex = await _ee().http_json_with_status("GET", f"{exam_service_url()}/exams", headers=headers, params=exam_list_params, timeout=2.0)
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
    elif _ee().is_cross_db_fallback_allowed():
        exams = await asyncio.to_thread(list_exams_sync, prof, keyword, limit)
    else:
        return norm_result(False, error=remote_err or "SERVICE_UNAVAILABLE")

    first_id = str(exams[0].get("id") or "") if exams and isinstance(exams[0], dict) else ""
    recent_jobs: List[Dict[str, Any]] = []
    if not keyword:
        raw_jobs = await asyncio.to_thread(_ee()._fetch_recent_generation_jobs_sync, prof.get("user_id") or uid, 5)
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
            _ee().http_get_json(f"{document_service_url()}/documents", headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "false"}, timeout=2.0),
            _ee().http_get_json(f"{document_service_url()}/documents", headers=headers, params={"scope": "shared", "limit": 250, "group_by_lineage": "false"}, timeout=2.0),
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
        if missing and _ee().is_cross_db_fallback_allowed():
            rows = await asyncio.to_thread(fallback_get_documents_by_ids, missing, columns="id, name", db_query_fn=_ee().db_query, require_store=False)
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
    if not uid or not _ee().has_backing_store(AI_DB):
        return []
    try:
        return _ee().db_query(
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
    if not book_id or not topic_query or not _ee().is_cross_db_fallback_allowed() or not _ee().has_backing_store(DOCS_DB):
        return False
    topic_norm = " ".join(_clean_alpha_tokens(topic_query))
    tokens = [t for t in topic_norm.split() if len(t) >= 2]
    if not tokens:
        return True
    try:
        ch_rows = fallback_doc_chapters(doc_id=book_id, limit=80, db_query_fn=_ee().db_query)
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
                db_query_fn=_ee().db_query,
            )
            if matched_rows:
                chunk_rows.extend(matched_rows)
        if not chunk_rows:
            chunk_rows = fallback_query_doc_chunks(
                "SELECT chapter, text_snippet FROM document_chunks WHERE document_id = ? LIMIT 60",
                (book_id,),
                db_query_fn=_ee().db_query,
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
    if not topic_query or not _ee().is_cross_db_fallback_allowed() or not _ee().has_backing_store(DOCS_DB):
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    rows = fallback_list_documents(
        columns="id, user_id, name, subject, is_shared",
        limit=200,
        db_query_fn=_ee().db_query,
    )
    accessible = [r for r in rows if can_access_document(r, uid, email)]
    if not accessible:
        return {"ok": True, "bookId": book_id, "bookName": book_name}
    active_row = next((r for r in accessible if str(r.get("id") or "").strip() == book_id), None)
    content_match = False
    if active_row and match_text_score(topic_query, f"{active_row.get('name') or ''} {active_row.get('subject') or ''}") < 0.45:
        content_match = _ee()._topic_present_in_book_content_sync(book_id, topic_query)
    return _reconcile_book_with_rows(accessible, book_id, book_name, topic_query, content_match=content_match)


async def _fetch_accessible_docs_http(uid: str, email: str, ctx: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    headers = build_internal_headers(uid, email, role, ctx)
    my_url = f"{document_service_url()}/documents"
    raw_my, raw_shared = await asyncio.gather(
        _ee().http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "false"}, timeout=2.5),
        _ee().http_get_json(my_url, headers=headers, params={"scope": "shared", "limit": 200, "group_by_lineage": "false"}, timeout=2.5),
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
