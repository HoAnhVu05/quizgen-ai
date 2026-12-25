# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Exam DB & Normalization Helpers (`executors/exam_helpers.py`).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any, Dict, List, Optional

try:
    from ...copilot_media import extract_questions_from_chat_text
except (ImportError, ValueError):
    try:
        from src.copilot_media import extract_questions_from_chat_text
    except ImportError:
        from copilot_media import extract_questions_from_chat_text

try:
    from ..dev_db_fallback import fallback_query_exams, is_cross_db_fallback_allowed
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import fallback_query_exams, is_cross_db_fallback_allowed

from .common import (
    AI_DB,
    EXAM_DB,
    build_internal_headers,
    db_query,
    exam_service_url,
    has_backing_store,
    http_get_json,
    match_text_score,
)


def write_bytes_sync(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


def normalize_questions_for_export(questions: List[Any]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    for idx, raw_q in enumerate(questions, 1):
        if not isinstance(raw_q, dict):
            continue
        q_text = str(raw_q.get("question") or raw_q.get("question_text") or raw_q.get("content") or "").strip()
        if not q_text:
            continue
        raw_options = raw_q.get("options") or []
        norm_options: List[Dict[str, Any]] = []
        if isinstance(raw_options, list):
            for o_idx, opt in enumerate(raw_options):
                lbl = chr(65 + o_idx)
                if isinstance(opt, dict):
                    opt_lbl = str(opt.get("label") or opt.get("id") or lbl).strip().upper()
                    if len(opt_lbl) != 1 or opt_lbl not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                        opt_lbl = lbl
                    opt_text = re.sub(r"^[A-Za-z0-9][\.:\)]\s*", "", str(opt.get("text") or "").strip()).strip()
                    norm_options.append({"id": opt.get("id") or opt_lbl, "label": opt_lbl, "text": opt_text})
                else:
                    opt_text = re.sub(r"^[A-Za-z0-9][\.:\)]\s*", "", str(opt)).strip()
                    norm_options.append({"id": lbl, "label": lbl, "text": opt_text})

        correct_key = str(
            raw_q.get("correctAnswerId") or raw_q.get("correct_answer_id") or raw_q.get("correctAnswer") or "A"
        ).strip().upper()
        if len(correct_key) != 1 or correct_key not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            correct_key = "A"
        matched = False
        for o in norm_options:
            if o.get("label") == correct_key:
                o["id"] = correct_key
                matched = True
        if not matched and norm_options:
            norm_options[0]["id"] = correct_key

        normalized.append({
            "id": raw_q.get("id") or f"q-{idx}",
            "question": q_text,
            "options": norm_options,
            "correctAnswerId": correct_key,
            "correct_answer_id": correct_key,
            "correctLabel": correct_key,
            "explanation": str(raw_q.get("explanation") or "Theo kiến thức chuyên môn.").strip(),
            "bloomLevel": str(raw_q.get("bloomLevel") or raw_q.get("bloom_level") or "Thông hiểu").strip(),
        })
    return normalized


def load_saved_exam_questions_sync(
    prof: Dict[str, Any],
    exam_id: str = "",
    exam_title: str = "",
    fallback_latest: bool = False,
) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed() or not has_backing_store(EXAM_DB):
        return {"exam": None, "questions": [], "meta": {}}
    try:
        ex_sql = (
            "SELECT id, title, subject, faculty, university, duration_minutes, "
            "selected_question_ids, questions_snapshot, created_at FROM exams WHERE 1=1"
        )
        ex_params: List[Any] = []
        if prof.get("owner_ids") and prof.get("role") != "admin":
            ph = ",".join("?" for _ in prof["owner_ids"])
            ex_sql += f" AND LOWER(user_id) IN ({ph})"
            ex_params.extend([oid.lower() for oid in prof["owner_ids"]])

        if exam_id:
            ex_rows = fallback_query_exams(ex_sql + " AND id = ? LIMIT 1", tuple(ex_params + [exam_id]), db_query_fn=db_query)
        elif exam_title:
            kw = f"%{exam_title.lower()}%"
            ex_rows = fallback_query_exams(
                ex_sql + " AND (LOWER(title) LIKE ? OR LOWER(subject) LIKE ?) ORDER BY created_at DESC LIMIT 1",
                tuple(ex_params + [kw, kw]),
                db_query_fn=db_query,
            )
        elif fallback_latest:
            ex_rows = fallback_query_exams(ex_sql + " ORDER BY created_at DESC LIMIT 1", tuple(ex_params), db_query_fn=db_query)
        else:
            ex_rows = []
        if not ex_rows:
            return {"exam": None, "questions": [], "meta": {}}

        ex_row = ex_rows[0]
        loaded_qs: List[Any] = []
        if ex_row.get("questions_snapshot"):
            snap = json.loads(ex_row["questions_snapshot"]) if isinstance(ex_row["questions_snapshot"], str) else ex_row["questions_snapshot"]
            if isinstance(snap, list) and snap:
                loaded_qs = snap
        if not loaded_qs and ex_row.get("selected_question_ids"):
            q_ids = json.loads(ex_row["selected_question_ids"]) if isinstance(ex_row["selected_question_ids"], str) else ex_row["selected_question_ids"]
            if isinstance(q_ids, list) and q_ids:
                ph_q = ",".join("?" for _ in q_ids)
                q_rows = fallback_query_exams(f"SELECT * FROM questions WHERE id IN ({ph_q})", tuple(q_ids), db_query_fn=db_query)
                q_map = {str(r["id"]): r for r in q_rows}
                loaded_qs = [q_map[str(qid)] for qid in q_ids if str(qid) in q_map]

        meta = {
            "examTitle": ex_row.get("title"),
            "subjectName": ex_row.get("subject"),
            "facultyName": ex_row.get("faculty"),
            "universityName": ex_row.get("university"),
            "examDuration": ex_row.get("duration_minutes"),
        }
        return {"exam": ex_row, "questions": loaded_qs, "meta": meta}
    except Exception:
        return {"exam": None, "questions": [], "meta": {}}


def inspect_exam_sync(prof: Dict[str, Any], exam_id: str, keyword: str, limit: int) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {"error": f"EXAM_NOT_FOUND:{exam_id or keyword}"}
    owner_ids = [oid.lower() for oid in (prof.get("owner_ids") or [])]
    owner_sql = ""
    owner_params: List[Any] = []
    if owner_ids and prof.get("role") != "admin":
        ph = ",".join("?" for _ in owner_ids)
        owner_sql = f" AND LOWER(user_id) IN ({ph})"
        owner_params = owner_ids

    cols = "id, user_id, title, subject, faculty, university, duration_minutes, exam_codes, selected_question_ids, questions_snapshot, format, created_at"
    if exam_id:
        exam_rows = fallback_query_exams(f"SELECT {cols} FROM exams WHERE id = ?{owner_sql} LIMIT 1", tuple([exam_id] + owner_params), db_query_fn=db_query)
    else:
        candidates = fallback_query_exams(
            f"SELECT {cols} FROM exams WHERE 1=1{owner_sql} ORDER BY created_at DESC LIMIT 80",
            tuple(owner_params),
            db_query_fn=db_query,
        )
        scored = [
            (-match_text_score(keyword, f"{r.get('title', '')} {r.get('subject', '')}"), i, r)
            for i, r in enumerate(candidates)
            if not keyword or match_text_score(keyword, f"{r.get('title', '')} {r.get('subject', '')}") > 0.0
        ]
        scored.sort(key=lambda x: (x[0], x[1]))
        exam_rows = [x[2] for x in scored[:5]]
    if not exam_rows:
        return {"error": f"EXAM_NOT_FOUND:{exam_id or keyword}"}

    ex = exam_rows[0]
    try:
        exam_codes = json.loads(ex["exam_codes"]) if isinstance(ex.get("exam_codes"), str) else (ex.get("exam_codes") or [])
    except Exception:
        exam_codes = []
    try:
        q_ids = json.loads(ex["selected_question_ids"]) if isinstance(ex.get("selected_question_ids"), str) else (ex.get("selected_question_ids") or [])
    except Exception:
        q_ids = []

    detailed: List[Dict[str, Any]] = []
    if q_ids:
        sub = [str(qid) for qid in q_ids[:limit] if qid]
        if sub:
            ph = ",".join("?" for _ in sub)
            q_rows = fallback_query_exams(
                f"SELECT id, textbook_name, chapter, bloom_level, question_text, options, correct_answer_id, explanation FROM questions WHERE id IN ({ph})",
                tuple(sub),
                db_query_fn=db_query,
            )
            q_map = {}
            for r in q_rows:
                if isinstance(r.get("options"), str):
                    try:
                        r["options"] = json.loads(r["options"])
                    except Exception:
                        pass
                q_map[r["id"]] = r
            detailed = [q_map[qid] for qid in sub if qid in q_map]
    if not detailed and ex.get("questions_snapshot"):
        try:
            snap = json.loads(ex["questions_snapshot"]) if isinstance(ex["questions_snapshot"], str) else ex["questions_snapshot"]
            if isinstance(snap, list):
                detailed = snap[:limit]
        except Exception:
            pass

    variant_rows = fallback_query_exams(
        "SELECT exam_code, answer_keys FROM exam_variants WHERE exam_id = ? ORDER BY exam_code ASC LIMIT 6",
        (ex["id"],),
        db_query_fn=db_query,
    )
    answer_keys: List[Any] = []
    variant_codes: List[str] = []
    for idx_v, vr in enumerate(variant_rows):
        variant_codes.append(str(vr.get("exam_code") or ""))
        if idx_v == 0:
            raw_ak = vr.get("answer_keys")
            try:
                parsed = json.loads(raw_ak) if isinstance(raw_ak, str) else (raw_ak or [])
                if isinstance(parsed, list):
                    answer_keys = parsed[:limit]
            except Exception:
                pass

    return {
        "exam": {
            "id": ex["id"],
            "title": ex["title"],
            "subject": ex["subject"],
            "faculty": ex.get("faculty"),
            "university": ex.get("university"),
            "durationMinutes": ex.get("duration_minutes"),
            "format": ex.get("format"),
            "createdAt": ex.get("created_at"),
            "examCodes": exam_codes or variant_codes,
            "totalQuestions": len(q_ids),
        },
        "questions": detailed,
        "answerKeys": answer_keys,
        "otherMatches": [{"id": r["id"], "title": r["title"], "subject": r["subject"]} for r in exam_rows[1:]],
    }


def list_exams_sync(prof: Dict[str, Any], keyword: str, limit: int) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    sql = "SELECT id, title, subject, duration_minutes, format, created_at FROM exams WHERE 1=1 "
    params: List[Any] = []
    owner_ids = prof.get("owner_ids") or []
    if owner_ids and prof.get("role") != "admin":
        ph = ",".join("?" for _ in owner_ids)
        sql += f"AND LOWER(user_id) IN ({ph}) "
        params.extend([oid.lower() for oid in owner_ids])
    sql += "ORDER BY created_at DESC LIMIT ?"
    params.append(max(limit, 80) if keyword else limit)
    rows = fallback_query_exams(sql, tuple(params), db_query_fn=db_query)
    if not keyword:
        return rows[:limit]
    scored = [
        (-match_text_score(keyword, f"{r.get('title', '')} {r.get('subject', '')}"), i, r)
        for i, r in enumerate(rows)
        if match_text_score(keyword, f"{r.get('title', '')} {r.get('subject', '')}") > 0.0
    ]
    scored.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in scored[:limit]]


def _load_local_chat_questions_sync(uid: str, email: str) -> List[Any]:
    if not has_backing_store(AI_DB):
        return []
    t_uids = [u for u in (uid, email) if u and u != "guest-copilot"] or ([uid] if uid else [])
    if not t_uids:
        return []
    ph = ",".join("?" for _ in t_uids)
    rows = db_query(
        AI_DB,
        f"SELECT content, actions FROM copilot_messages WHERE user_id IN ({ph}) AND role = 'assistant' ORDER BY created_at DESC LIMIT 10",
        tuple(t_uids),
        search_path="ai,public",
    )
    for row in rows:
        raw_acts = row.get("actions")
        if isinstance(raw_acts, str):
            try:
                raw_acts = json.loads(raw_acts)
            except Exception:
                raw_acts = None
        if isinstance(raw_acts, dict):
            raw_acts = [raw_acts]
        if isinstance(raw_acts, list):
            for act in raw_acts:
                d = (act.get("data") if isinstance(act.get("data"), dict) else act) if isinstance(act, dict) else {}
                if isinstance(d.get("questions"), list) and d["questions"]:
                    return list(d["questions"])
    cands = [extract_questions_from_chat_text(r.get("content") or "") for r in rows]
    cands = [c for c in cands if c]
    return max(cands, key=len) if cands else []


def load_workspace_and_chat_questions_sync(prof: Dict[str, Any], uid: str, email: str, target_exam_id: str) -> Dict[str, Any]:
    ws_qs: List[Any] = []
    ws_meta: Dict[str, Any] = {}
    if is_cross_db_fallback_allowed() and prof.get("owner_ids") and has_backing_store(EXAM_DB):
        lowers = [o.lower() for o in prof["owner_ids"] if o != "guest-copilot"]
        if lowers:
            ph = ",".join("?" for _ in lowers)
            ws_rows = fallback_query_exams(
                f"SELECT questions_json, exam_meta_json FROM user_workspace_syncs WHERE LOWER(user_id) IN ({ph}) ORDER BY updated_at_ms DESC LIMIT 1",
                tuple(lowers),
                db_query_fn=db_query,
            )
            if ws_rows:
                try:
                    p_qs = json.loads(ws_rows[0].get("questions_json") or "[]")
                    if isinstance(p_qs, list):
                        ws_qs = p_qs
                except Exception:
                    pass
                try:
                    p_m = json.loads(ws_rows[0].get("exam_meta_json") or "{}")
                    if isinstance(p_m, dict):
                        ws_meta = p_m
                except Exception:
                    pass

    exam_db_qs: List[Any] = []
    if target_exam_id:
        loaded = load_saved_exam_questions_sync(prof, exam_id=target_exam_id)
        exam_db_qs = loaded["questions"]
        if loaded["meta"] and not ws_meta:
            ws_meta = loaded["meta"]

    chat_qs: List[Any] = []
    if not exam_db_qs and not ws_qs:
        chat_qs = _load_local_chat_questions_sync(uid, email)

    return {"ws_qs": ws_qs, "ws_meta": ws_meta, "exam_db_qs": exam_db_qs, "chat_qs": chat_qs}


async def inspect_exam_async(
    prof: Dict[str, Any],
    exam_id: str,
    keyword: str,
    limit: int,
    ctx: Optional[Dict[str, Any]] = None,
    *,
    http_get_fn: Optional[Any] = None,
) -> Dict[str, Any]:
    uid = str(prof.get("user_id") or (ctx or {}).get("userId") or "").strip()
    email = str(prof.get("email") or (ctx or {}).get("userEmail") or "").strip().lower()
    role = str(prof.get("role") or (ctx or {}).get("userRole") or "lecturer").strip().lower()
    headers = build_internal_headers(uid, email, role, ctx)
    params: Dict[str, Any] = {"limit": limit}
    if exam_id:
        params["exam_id"] = exam_id
    if keyword:
        params["keyword"] = keyword
    if prof.get("owner_ids"):
        params["owner_ids"] = ",".join(str(x) for x in prof["owner_ids"] if x)
    get_fn = http_get_fn or http_get_json
    remote = await get_fn(f"{exam_service_url()}/exams/internal/inspect", headers=headers, params=params, timeout=2.5)
    if isinstance(remote, dict) and isinstance(remote.get("exam"), dict):
        return {
            "exam": remote["exam"],
            "questions": list(remote.get("questions") or []),
            "answerKeys": list(remote.get("answerKeys") or []),
            "otherMatches": list(remote.get("otherMatches") or []),
        }
    if is_cross_db_fallback_allowed():
        return await asyncio.to_thread(inspect_exam_sync, prof, exam_id, keyword, limit)
    return {"error": f"EXAM_NOT_FOUND:{exam_id or keyword}"}


async def load_saved_exam_questions_async(
    prof: Dict[str, Any],
    exam_id: str = "",
    exam_title: str = "",
    fallback_latest: bool = False,
    ctx: Optional[Dict[str, Any]] = None,
    *,
    http_get_fn: Optional[Any] = None,
) -> Dict[str, Any]:
    uid = str(prof.get("user_id") or (ctx or {}).get("userId") or "").strip()
    email = str(prof.get("email") or (ctx or {}).get("userEmail") or "").strip().lower()
    role = str(prof.get("role") or (ctx or {}).get("userRole") or "lecturer").strip().lower()
    headers = build_internal_headers(uid, email, role, ctx)
    params: Dict[str, Any] = {"limit": 200}
    if exam_id:
        params["exam_id"] = exam_id
    if exam_title:
        params["keyword"] = exam_title
    if fallback_latest:
        params["fallback_latest"] = "true"
    if prof.get("owner_ids"):
        params["owner_ids"] = ",".join(str(x) for x in prof["owner_ids"] if x)
    get_fn = http_get_fn or http_get_json
    remote = await get_fn(f"{exam_service_url()}/exams/internal/inspect", headers=headers, params=params, timeout=2.5)
    if isinstance(remote, dict) and isinstance(remote.get("exam"), dict):
        ex = remote["exam"]
        meta = {
            "examTitle": ex.get("title"),
            "subjectName": ex.get("subject"),
            "facultyName": ex.get("faculty"),
            "universityName": ex.get("university"),
            "examDuration": ex.get("durationMinutes"),
        }
        return {"exam": ex, "questions": list(remote.get("questions") or []), "meta": meta}
    if is_cross_db_fallback_allowed():
        return await asyncio.to_thread(load_saved_exam_questions_sync, prof, exam_id, exam_title, fallback_latest)
    return {"exam": None, "questions": [], "meta": {}}


async def load_workspace_and_chat_questions_async(
    prof: Dict[str, Any],
    uid: str,
    email: str,
    target_exam_id: str,
    ctx: Optional[Dict[str, Any]] = None,
    *,
    http_get_fn: Optional[Any] = None,
) -> Dict[str, Any]:
    eff_uid = str(prof.get("user_id") or uid or "").strip()
    eff_email = str(prof.get("email") or email or "").strip().lower()
    role = str(prof.get("role") or (ctx or {}).get("userRole") or "lecturer").strip().lower()
    headers = build_internal_headers(eff_uid, eff_email, role, ctx)
    get_fn = http_get_fn or http_get_json

    ws_qs: List[Any] = []
    ws_meta: Dict[str, Any] = {}
    used_http_ws = False
    remote_ws = await get_fn(
        f"{exam_service_url()}/exams/workspace/sync",
        headers=headers,
        params={"user_id": eff_uid} if eff_uid else None,
        timeout=2.0,
    )
    if isinstance(remote_ws, dict) and ("questions" in remote_ws or "source" in remote_ws):
        used_http_ws = True
        if isinstance(remote_ws.get("questions"), list):
            ws_qs = list(remote_ws["questions"])
        if isinstance(remote_ws.get("examMeta"), dict):
            ws_meta = dict(remote_ws["examMeta"])

    exam_db_qs: List[Any] = []
    if target_exam_id:
        loaded = await load_saved_exam_questions_async(prof, exam_id=target_exam_id, ctx=ctx, http_get_fn=get_fn)
        exam_db_qs = loaded["questions"]
        if loaded["meta"] and not ws_meta:
            ws_meta = loaded["meta"]

    if not used_http_ws and is_cross_db_fallback_allowed():
        fb = await asyncio.to_thread(load_workspace_and_chat_questions_sync, prof, uid, email, target_exam_id)
        if not ws_qs and fb.get("ws_qs"):
            ws_qs = fb["ws_qs"]
        if not ws_meta and fb.get("ws_meta"):
            ws_meta = fb["ws_meta"]
        if not exam_db_qs and fb.get("exam_db_qs"):
            exam_db_qs = fb["exam_db_qs"]
        chat_qs = fb.get("chat_qs") or []
    else:
        chat_qs = [] if (exam_db_qs or ws_qs) else await asyncio.to_thread(_load_local_chat_questions_sync, uid, email)

    return {"ws_qs": ws_qs, "ws_meta": ws_meta, "exam_db_qs": exam_db_qs, "chat_qs": chat_qs}
