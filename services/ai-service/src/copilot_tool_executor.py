# -*- coding: utf-8 -*-
"""
Quanta Copilot Tool Executor & Safe Action Gating:
- Thực thi 24 công cụ (17 Read Tools chạy tự động, 7 Action Tools trả về thẻ tương tác an toàn hoặc Bàn tay ảo).
- Hỗ trợ cơ chế tự sửa lỗi (Self-Correction): khi tool lỗi hoặc thiếu tham số, trả về error + hint cho LLM.
"""

import asyncio
import json
import os
import re
import sqlite3
import uuid
from typing import Any, Dict, List, Optional

try:
    from .copilot_media import (
        CHAT_EXPORTS_DIR,
        extract_questions_from_chat_text,
        save_questions_docx_file,
        slugify_vietnamese_filename,
    )
    from .copilot_context_broker import (
        _extract_person_keyword,
        _strip_accents,
        find_matching_channels,
        find_matching_friends,
        get_qgroup_room_messages,
        get_recent_forum_posts,
        get_user_friend_and_group_requests,
        get_user_qgroup_entities,
        lookup_ui_addresses,
        validate_virtual_hands_call,
    )
    from .web_search_helper import run_external_web_search
    from .copilot_system_rag import async_query_system_knowledge
    from .copilot_memory import (
        forget_user_memory_tool,
        save_user_memory_tool,
        search_chat_history_tool,
    )
except ImportError:
    from src.copilot_media import (
        CHAT_EXPORTS_DIR,
        extract_questions_from_chat_text,
        save_questions_docx_file,
        slugify_vietnamese_filename,
    )
    from src.copilot_context_broker import (
        _extract_person_keyword,
        _strip_accents,
        find_matching_channels,
        find_matching_friends,
        get_qgroup_room_messages,
        get_recent_forum_posts,
        get_user_friend_and_group_requests,
        get_user_qgroup_entities,
        lookup_ui_addresses,
        validate_virtual_hands_call,
    )
    from src.web_search_helper import run_external_web_search
    from src.copilot_system_rag import async_query_system_knowledge
    from src.copilot_memory import (
        forget_user_memory_tool,
        save_user_memory_tool,
        search_chat_history_tool,
    )

SERVICES_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))


def _write_bytes_sync(path: str, data: bytes) -> None:
    with open(path, "wb") as f:
        f.write(data)
DOCS_DB = os.path.join(SERVICES_ROOT, "document-service/data/documents.db")
EXAM_DB = os.path.join(SERVICES_ROOT, "exam-service/data/exam.db")
AUTH_DB = os.path.join(SERVICES_ROOT, "auth-service/data/auth.db")
PAYMENT_DB = os.path.join(SERVICES_ROOT, "payment-service/data/payment.db")
SUPPORT_DB = os.path.join(SERVICES_ROOT, "support-service/data/support.db")

_EXPLORATORY_PATTERNS = re.compile(
    r"(\?|làm sao|như thế nào|cách nào|hướng dẫn|có thể|được không|giải thích|tư vấn|gợi ý|thử xem|là gì)",
    re.IGNORECASE,
)
_EXPLICIT_SUBMIT_PATTERNS = re.compile(
    r"(gửi ngay|tạo ticket ngay|gửi luôn|nạp ngay|import ngay|áp dụng ngay|sửa ngay|cập nhật ngay|đưa vào ngay)",
    re.IGNORECASE,
)


def apply_safe_action_gating(action_type: str, data: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    """Fix #4: Ngăn auto-execute/auto-submit khi người dùng chỉ đang hỏi thăm dò hoặc chưa đủ thông tin."""
    msg = (user_message or "").strip()
    is_exploratory = bool(_EXPLORATORY_PATTERNS.search(msg)) and not bool(_EXPLICIT_SUBMIT_PATTERNS.search(msg))
    has_explicit_cmd = bool(_EXPLICIT_SUBMIT_PATTERNS.search(msg))

    if action_type == "support_ticket":
        desc = str(data.get("description") or "").strip()
        if is_exploratory or not has_explicit_cmd or len(desc) < 20:
            data["autoSubmit"] = False
    elif action_type == "import_exam":
        if is_exploratory or not has_explicit_cmd:
            data["autoExecute"] = False
    elif action_type == "patch_question":
        if is_exploratory or not has_explicit_cmd:
            data["autoExecute"] = False
    return data


def _to_plain(val: Any) -> Any:
    """Chuyển đổi Protobuf RepeatedComposite/MapComposite từ Gemini sang Python list/dict thuần."""
    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if isinstance(val, dict):
        return {str(k): _to_plain(v) for k, v in val.items()}
    if hasattr(val, "items"):
        return {str(k): _to_plain(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)) or hasattr(val, "__iter__"):
        return [_to_plain(x) for x in val]
    return str(val)


def _normalize_questions_for_export(questions: List[Any]) -> List[Dict[str, Any]]:
    """Chuẩn hóa danh sách câu hỏi và phương án A, B, C, D để tương thích 100% với exam-service và bộ xuất tài liệu."""
    normalized: List[Dict[str, Any]] = []
    for idx, raw_q in enumerate(questions, 1):
        if not isinstance(raw_q, dict):
            continue
        q_text = str(raw_q.get("question") or raw_q.get("question_text") or raw_q.get("content") or "").strip()
        if not q_text:
            continue
        raw_options = raw_q.get("options") or []
        norm_options = []
        if isinstance(raw_options, list):
            for o_idx, opt in enumerate(raw_options):
                lbl = chr(65 + o_idx)
                if isinstance(opt, dict):
                    opt_lbl = str(opt.get("label") or opt.get("id") or lbl).strip().upper()
                    if len(opt_lbl) != 1 or opt_lbl not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                        opt_lbl = lbl
                    opt_text = str(opt.get("text") or "").strip()
                    opt_text = re.sub(r'^[A-Za-z0-9][\.:\)]\s*', '', opt_text).strip()
                    norm_options.append({
                        "id": opt.get("id") or opt_lbl,
                        "label": opt_lbl,
                        "text": opt_text,
                    })
                else:
                    opt_text = re.sub(r'^[A-Za-z0-9][\.:\)]\s*', '', str(opt)).strip()
                    norm_options.append({
                        "id": lbl,
                        "label": lbl,
                        "text": opt_text,
                    })

        correct_key = str(raw_q.get("correctAnswerId") or raw_q.get("correct_answer_id") or raw_q.get("correctAnswer") or "A").strip().upper()
        if len(correct_key) != 1 or correct_key not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            correct_key = "A"

        # Đảm bảo ít nhất một option có id trùng với correct_key
        has_matching_id = False
        for o in norm_options:
            if o.get("label") == correct_key:
                o["id"] = correct_key
                has_matching_id = True
        if not has_matching_id and norm_options:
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


def _has_backing_store(path: str) -> bool:
    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import is_postgres_active
    return is_postgres_active() or os.path.exists(path)


def _serialize_sql_value(val: Any) -> Any:
    from datetime import date, datetime
    from decimal import Decimal
    from uuid import UUID

    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return int(val) if val == val.to_integral_value() else float(val)
    if isinstance(val, UUID):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return bytes(val).decode("utf-8", errors="replace")
    return val


def _db_query(db_path: str, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import open_db_connection

    conn = open_db_connection(
        db_path,
        search_path="auth,documents,exams,ai,rag,payments,support,admin,social,public",
        readonly=True,
        timeout=5.0,
    )
    if not conn:
        return []
    try:
        rows = conn.execute(sql, params).fetchall()
        return [{str(k): _serialize_sql_value(v) for k, v in dict(r).items()} for r in rows]
    finally:
        conn.close()


def _load_saved_exam_questions(
    prof: Dict[str, Any],
    exam_id: str = "",
    exam_title: str = "",
    fallback_latest: bool = False,
) -> Dict[str, Any]:
    """Nạp bộ câu hỏi và metadata của đề thi đã lưu từ exam.db theo phân quyền chủ sở hữu."""
    if not _has_backing_store(EXAM_DB):
        return {"exam": None, "questions": [], "meta": {}}
    try:
        ex_sql = (
            "SELECT id, title, subject, faculty, university, duration_minutes, "
            "selected_question_ids, questions_snapshot, created_at FROM exams WHERE 1=1"
        )
        ex_params: List[Any] = []
        if prof["owner_ids"] and prof["role"] != "admin":
            ph = ",".join("?" for _ in prof["owner_ids"])
            ex_sql += f" AND LOWER(user_id) IN ({ph})"
            ex_params.extend([oid.lower() for oid in prof["owner_ids"]])

        if exam_id:
            ex_rows = _db_query(EXAM_DB, ex_sql + " AND id = ? LIMIT 1", tuple(ex_params + [exam_id]))
        elif exam_title:
            kw = f"%{exam_title.lower()}%"
            ex_rows = _db_query(
                EXAM_DB,
                ex_sql + " AND (LOWER(title) LIKE ? OR LOWER(subject) LIKE ?) ORDER BY created_at DESC LIMIT 1",
                tuple(ex_params + [kw, kw]),
            )
        elif fallback_latest:
            ex_rows = _db_query(EXAM_DB, ex_sql + " ORDER BY created_at DESC LIMIT 1", tuple(ex_params))
        else:
            ex_rows = []

        if not ex_rows:
            return {"exam": None, "questions": [], "meta": {}}

        ex_row = ex_rows[0]
        loaded_qs: List[Any] = []
        if ex_row.get("questions_snapshot"):
            snap = (
                json.loads(ex_row["questions_snapshot"])
                if isinstance(ex_row["questions_snapshot"], str)
                else ex_row["questions_snapshot"]
            )
            if isinstance(snap, list) and snap:
                loaded_qs = snap
        if not loaded_qs and ex_row.get("selected_question_ids"):
            q_ids = (
                json.loads(ex_row["selected_question_ids"])
                if isinstance(ex_row["selected_question_ids"], str)
                else ex_row["selected_question_ids"]
            )
            if isinstance(q_ids, list) and q_ids:
                ph_q = ",".join("?" for _ in q_ids)
                q_rows = _db_query(EXAM_DB, f"SELECT * FROM questions WHERE id IN ({ph_q})", tuple(q_ids))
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
    except Exception as ex_load_err:
        print(f"[EXPORT] Warning loading exam {exam_id or exam_title}: {ex_load_err}")
        return {"exam": None, "questions": [], "meta": {}}


def _can_access_document(doc_row: Dict[str, Any], effective_user_id: str, user_email: str) -> bool:
    """Chỉ cho phép truy cập giáo trình nếu là chủ sở hữu hoặc giáo trình được chia sẻ công khai."""
    if bool(doc_row.get("is_shared")):
        return True
    owner_keys = {k.strip().lower() for k in (effective_user_id, user_email) if k and k.strip().lower() not in ("", "guest-copilot")}
    row_uid = str(doc_row.get("user_id") or "").strip().lower()
    return bool(row_uid and row_uid in owner_keys)


def _resolve_verified_user_profile(effective_user_id: str, user_email: str, context: Dict[str, Any]) -> Dict[str, Any]:
    """Lấy thông tin user thật từ auth.db để dùng cho tenant-isolation & metadata xuất đề."""
    profile: Dict[str, Any] = {
        "owner_ids": [],
        "email": (context.get("verifiedUserEmail") or user_email or "").strip().lower(),
        "role": str(context.get("verifiedUserRole") or context.get("userRole") or "").strip().lower(),
        "university": str(context.get("universityName") or "").strip(),
        "faculty": str(context.get("facultyName") or "").strip(),
    }
    raw_ids = [
        x for x in (context.get("verifiedUserId"), effective_user_id, profile["email"])
        if x and str(x).strip()
    ]
    seen_ids: List[str] = []
    for x in raw_ids:
        sx = str(x).strip()
        if sx not in seen_ids:
            seen_ids.append(sx)
    if _has_backing_store(AUTH_DB) and seen_ids:
        for cand in list(seen_ids):
            if cand == "guest-copilot":
                continue
            rows = _db_query(
                AUTH_DB,
                "SELECT id, email, role, university, faculty, department FROM users WHERE id = ? OR LOWER(email) = LOWER(?) LIMIT 1",
                (cand, cand),
            )
            if rows:
                r = rows[0]
                if r.get("id") and r["id"] not in seen_ids:
                    seen_ids.insert(0, r["id"])
                if r.get("email"):
                    profile["email"] = str(r["email"]).strip().lower()
                if r.get("role"):
                    profile["role"] = str(r["role"]).strip().lower()
                if r.get("university") and not profile["university"]:
                    profile["university"] = str(r["university"]).strip()
                if (r.get("faculty") or r.get("department")) and not profile["faculty"]:
                    profile["faculty"] = str(r.get("faculty") or r.get("department")).strip()
                break
    profile["owner_ids"] = seen_ids
    return profile


async def execute_copilot_tool(
    name: str,
    raw_args: Dict[str, Any],
    context: Dict[str, Any],
    user_message: str,
    generator: Any = None,
) -> Dict[str, Any]:
    """
    Thực thi 1 tool từ Gemini FunctionCall.
    Trả về: {"result": dict, "action": Optional[dict], "rag_sources": List[dict]}
    """
    args = _to_plain(raw_args) or {}
    effective_user_id = str(context.get("userId") or context.get("userEmail") or "").strip()
    user_email = str(context.get("userEmail") or "").strip().lower()
    rag_sources: List[Dict[str, Any]] = []

    try:
        if name == "list_documents":
            include_shared = args.get("include_shared", True)
            keyword = str(args.get("keyword") or "").strip().lower()
            rows = _db_query(
                DOCS_DB,
                "SELECT id, user_id, name, total_pages, chapters_count, status, progress, is_shared, author_name "
                "FROM documents ORDER BY is_shared DESC, id DESC",
            )
            filtered = []
            own_count = 0
            shared_count = 0
            owner_keys = {k for k in (effective_user_id.lower(), user_email) if k and k != "guest-copilot"}
            for r in rows:
                row_uid = str(r.get("user_id") or "").strip().lower()
                is_owner = bool(row_uid and row_uid in owner_keys)
                is_shared = bool(r.get("is_shared"))
                if not is_owner and not (include_shared and is_shared):
                    continue
                if keyword and keyword not in str(r.get("name") or "").lower():
                    continue
                if is_owner:
                    own_count += 1
                elif is_shared:
                    shared_count += 1
                filtered.append({
                    "id": r["id"],
                    "name": r["name"],
                    "totalPages": r["total_pages"],
                    "chaptersCount": r["chapters_count"],
                    "status": r["status"],
                    "isShared": is_shared,
                    "authorName": r.get("author_name"),
                })
            max_items = 40
            return {
                "result": {
                    "count": len(filtered),
                    "ownCount": own_count,
                    "sharedCount": shared_count,
                    "totalSystemDocs": len(rows),
                    "truncated": len(filtered) > max_items,
                    "documents": filtered[:max_items],
                },
                "action": None,
                "rag_sources": [],
            }

        if name == "get_document_chapters":
            doc_id = str(args.get("document_id") or context.get("documentId") or "").strip()
            if not doc_id:
                return {"result": {"error": "Thiếu document_id", "hint": "Hãy gọi list_documents trước để lấy document_id hợp lệ."}, "action": None, "rag_sources": []}
            doc_rows = _db_query(DOCS_DB, "SELECT id, user_id, is_shared FROM documents WHERE id = ?", (doc_id,))
            if not doc_rows:
                return {"result": {"error": f"Không tìm thấy tài liệu {doc_id}"}, "action": None, "rag_sources": []}
            if not _can_access_document(doc_rows[0], effective_user_id, user_email):
                return {"result": {"error": "Bạn không có quyền truy cập giáo trình riêng tư này."}, "action": None, "rag_sources": []}
            chapters = _db_query(
                DOCS_DB,
                "SELECT chapter_index, title, page_start, page_end FROM document_chapters WHERE document_id = ? ORDER BY chapter_index ASC",
                (doc_id,),
            )
            if not chapters:
                return {"result": {"document_id": doc_id, "chapters": [], "note": "Giáo trình chưa có mục lục chương tách riêng; có thể dùng read_document_pages hoặc search_textbook_rag."}, "action": None, "rag_sources": []}
            return {"result": {"document_id": doc_id, "chapters": chapters}, "action": None, "rag_sources": []}

        if name == "get_document_status":
            doc_id = str(args.get("document_id") or context.get("documentId") or "").strip()
            if not doc_id:
                return {"result": {"error": "Thiếu document_id", "hint": "Gọi list_documents để tìm ID tài liệu."}, "action": None, "rag_sources": []}
            rows = _db_query(
                DOCS_DB,
                "SELECT id, user_id, name, status, progress, total_pages, chapters_count, error_message, is_shared FROM documents WHERE id = ?",
                (doc_id,),
            )
            if not rows:
                return {"result": {"error": f"Không tìm thấy tài liệu {doc_id}", "hint": "Gọi list_documents để kiểm tra lại ID."}, "action": None, "rag_sources": []}
            if not _can_access_document(rows[0], effective_user_id, user_email):
                return {"result": {"error": "Bạn không có quyền kiểm tra giáo trình riêng tư này."}, "action": None, "rag_sources": []}
            safe_doc = {k: v for k, v in rows[0].items() if k != "user_id"}
            return {"result": safe_doc, "action": None, "rag_sources": []}

        if name == "read_document_pages":
            doc_id = str(args.get("document_id") or context.get("documentId") or "").strip()
            if not doc_id:
                return {"result": {"error": "Thiếu document_id", "hint": "Gọi list_documents trước."}, "action": None, "rag_sources": []}
            p_start = max(1, int(args.get("page_start") or 1))
            p_end = min(p_start + 5, max(p_start, int(args.get("page_end") or (p_start + 3))))
            chap_q = str(args.get("chapter_query") or "").strip()

            doc_info = _db_query(DOCS_DB, "SELECT id, user_id, name, is_shared FROM documents WHERE id = ?", (doc_id,))
            if not doc_info:
                return {"result": {"error": f"Không tìm thấy tài liệu {doc_id}"}, "action": None, "rag_sources": []}
            if not _can_access_document(doc_info[0], effective_user_id, user_email):
                return {"result": {"error": "Bạn không có quyền đọc nội dung giáo trình riêng tư này."}, "action": None, "rag_sources": []}
            doc_name = doc_info[0]["name"] if doc_info else "Giáo trình"

            if chap_q:
                chunks = _db_query(
                    DOCS_DB,
                    "SELECT page_number, chapter, text_snippet FROM document_chunks WHERE document_id = ? AND LOWER(chapter) LIKE ? ORDER BY page_number ASC LIMIT 8",
                    (doc_id, f"%{chap_q.lower()}%"),
                )
            else:
                chunks = _db_query(
                    DOCS_DB,
                    "SELECT page_number, chapter, text_snippet FROM document_chunks WHERE document_id = ? AND page_number BETWEEN ? AND ? ORDER BY page_number ASC LIMIT 10",
                    (doc_id, p_start, p_end),
                )
            for c in chunks[:5]:
                rag_sources.append({"documentName": doc_name, "pageNumber": c["page_number"], "chapter": c.get("chapter") or ""})
            return {"result": {"document_id": doc_id, "document_name": doc_name, "pages": chunks}, "action": None, "rag_sources": rag_sources}

        if name == "search_textbook_rag":
            query = str(args.get("query") or user_message).strip()
            doc_id = str(args.get("document_id") or "").strip() or None
            if doc_id:
                doc_rows = _db_query(DOCS_DB, "SELECT id, user_id, is_shared FROM documents WHERE id = ?", (doc_id,))
                if not doc_rows:
                    return {"result": {"error": f"Không tìm thấy tài liệu {doc_id}"}, "action": None, "rag_sources": []}
                if not _can_access_document(doc_rows[0], effective_user_id, user_email):
                    return {"result": {"error": "Bạn không có quyền tìm kiếm trong giáo trình riêng tư này."}, "action": None, "rag_sources": []}

            accessible_rows = _db_query(DOCS_DB, "SELECT id, user_id, is_shared FROM documents")
            accessible_doc_ids = {
                str(r["id"]) for r in accessible_rows if _can_access_document(r, effective_user_id, user_email)
            }

            top_k = min(12, max(1, int(args.get("top_k") or 8)))
            rag_url = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/") + "/query-context"
            payload: Dict[str, Any] = {"query": query, "top_k": top_k * 2, "use_mmr": True, "expand_context": True}
            if doc_id:
                payload["document_id"] = doc_id

            chunks: List[Dict[str, Any]] = []
            try:
                import httpx
                async with httpx.AsyncClient(timeout=6.0) as client:
                    resp = await client.post(rag_url, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        raw_chunks = data.get("citationCards") or data.get("chunks") or []
                        chunks = [
                            rc for rc in raw_chunks
                            if str(rc.get("document_id") or rc.get("documentId") or doc_id or "") in accessible_doc_ids
                        ]
            except Exception as rag_err:
                print(f"[COPILOT-TOOL] RAG HTTP fallback: {rag_err}")

            # Fallback sang SQLite document_chunks nếu RAG service không trả về hoặc đang bận
            if not chunks:
                kw = f"%{query.split()[0].lower()}%" if query.split() else "%"
                sql = (
                    "SELECT c.document_id, d.name as documentName, d.user_id, d.is_shared, "
                    "c.page_number as pageNumber, c.chapter, c.text_snippet as textSnippet "
                    "FROM document_chunks c INNER JOIN documents d ON c.document_id = d.id "
                    "WHERE LOWER(c.text_snippet) LIKE ? "
                )
                params: list = [kw]
                if doc_id:
                    sql += "AND c.document_id = ? "
                    params.append(doc_id)
                sql += "LIMIT ?"
                params.append(top_k * 3)
                raw_sql_chunks = _db_query(DOCS_DB, sql, tuple(params))
                chunks = [rc for rc in raw_sql_chunks if _can_access_document(rc, effective_user_id, user_email)]

            condensed = []
            for rc in chunks[:top_k]:
                d_name = rc.get("documentName") or rc.get("document_name") or "Giáo trình"
                p_num = rc.get("pageNumber") or rc.get("page_number") or 1
                chap = rc.get("chapter") or ""
                excerpt = rc.get("highlightExcerpt") or rc.get("textSnippet") or rc.get("text") or ""
                condensed.append({"documentName": d_name, "pageNumber": p_num, "chapter": chap, "excerpt": excerpt[:1200]})
                rag_sources.append({"documentName": d_name, "pageNumber": p_num, "chapter": chap})

            return {"result": {"query": query, "matches": condensed}, "action": None, "rag_sources": rag_sources}

        if name == "search_question_bank":
            kw = str(args.get("keyword") or "").strip().lower()
            bloom = str(args.get("bloom_level") or "").strip()
            doc_id = str(args.get("document_id") or "").strip()
            limit = min(50, max(1, int(args.get("limit") or 10)))
            prof = _resolve_verified_user_profile(effective_user_id, user_email, context)
            owner_ids = prof["owner_ids"]
            sql = "SELECT id, textbook_name, chapter, bloom_level, question_text, options, correct_answer_id, explanation FROM questions WHERE 1=1 "
            params: List[Any] = []
            if owner_ids and prof["role"] != "admin":
                ph = ",".join("?" for _ in owner_ids)
                sql += f"AND LOWER(created_by) IN ({ph}) "
                params.extend([oid.lower() for oid in owner_ids])
            if kw:
                sql += "AND (LOWER(question_text) LIKE ? OR LOWER(chapter) LIKE ? OR LOWER(textbook_name) LIKE ?) "
                params.extend([f"%{kw}%", f"%{kw}%", f"%{kw}%"])
            if doc_id:
                sql += "AND document_id = ? "
                params.append(doc_id)
            sql += "ORDER BY created_at DESC LIMIT ?"
            fetch_limit = min(200, max(limit * 4, 80)) if bloom else limit
            params.append(fetch_limit)
            rows = _db_query(EXAM_DB, sql, tuple(params))
            if bloom:
                bloom_norm = _strip_accents(bloom)
                rows = [
                    r for r in rows
                    if bloom_norm in _strip_accents(str(r.get("bloom_level") or ""))
                ][:limit]
            for r in rows:
                if isinstance(r.get("options"), str):
                    try:
                        r["options"] = json.loads(r["options"])
                    except Exception:
                        pass
            return {"result": {"count": len(rows), "questions": rows}, "action": None, "rag_sources": []}

        if name == "list_saved_exams":
            limit = min(20, max(1, int(args.get("limit") or 10)))
            prof = _resolve_verified_user_profile(effective_user_id, user_email, context)
            owner_ids = prof["owner_ids"]
            sql = "SELECT id, title, subject, duration_minutes, format, created_at FROM exams WHERE 1=1 "
            params_ex: List[Any] = []
            if owner_ids and prof["role"] != "admin":
                ph = ",".join("?" for _ in owner_ids)
                sql += f"AND LOWER(user_id) IN ({ph}) "
                params_ex.extend([oid.lower() for oid in owner_ids])
            sql += "ORDER BY created_at DESC LIMIT ?"
            params_ex.append(limit)
            rows = _db_query(EXAM_DB, sql, tuple(params_ex))
            return {"result": {"count": len(rows), "exams": rows}, "action": None, "rag_sources": []}

        if name == "generate_questions_from_doc":
            doc_id = str(args.get("document_id") or context.get("documentId") or "").strip()
            topic = str(args.get("topic_or_chapter") or "").strip()
            count = min(10, max(1, int(args.get("count") or 5)))
            if not doc_id:
                return {"result": {"error": "Thiếu document_id", "hint": "Gọi list_documents để lấy document_id."}, "action": None, "rag_sources": []}
            doc_access = _db_query(DOCS_DB, "SELECT id, user_id, name, is_shared FROM documents WHERE id = ?", (doc_id,))
            if not doc_access:
                return {"result": {"error": f"Không tìm thấy tài liệu {doc_id}."}, "action": None, "rag_sources": []}
            if not _can_access_document(doc_access[0], effective_user_id, user_email):
                return {"result": {"error": "Bạn không có quyền sinh câu hỏi từ giáo trình riêng tư này."}, "action": None, "rag_sources": []}
            if not generator:
                return {"result": {"error": "Generator chưa sẵn sàng."}, "action": None, "rag_sources": []}

            chunks = _db_query(
                DOCS_DB,
                "SELECT page_number, chapter, text_snippet FROM document_chunks WHERE document_id = ? "
                + ("AND LOWER(chapter) LIKE ? " if topic else "")
                + "ORDER BY page_number ASC LIMIT 8",
                (doc_id, f"%{topic.lower()}%") if topic else (doc_id,),
            )
            if not chunks:
                chunks = _db_query(DOCS_DB, "SELECT page_number, chapter, text_snippet FROM document_chunks WHERE document_id = ? LIMIT 6", (doc_id,))
            context_text = "\n\n".join(f"[Trang {c['page_number']}] {c['text_snippet']}" for c in chunks)
            if not context_text.strip():
                return {"result": {"error": f"Tài liệu {doc_id} chưa có nội dung trích xuất."}, "action": None, "rag_sources": []}

            doc_rows = _db_query(DOCS_DB, "SELECT name FROM documents WHERE id = ?", (doc_id,))
            doc_name = doc_rows[0]["name"] if doc_rows else "Giáo trình"
            bloom_matrix = {
                "nhanBiet": max(1, count // 3),
                "thongHieu": max(1, count // 3),
                "vanDung": max(0, count - 2 * max(1, count // 3)),
                "phanTich": 0,
            }
            # Chuẩn bị format chunks tương thích với generator.generate_questions_from_context
            formatted_chunks = [
                {
                    "chunk_id": f"chk-{doc_id}-{idx+1}",
                    "id": f"chk-{doc_id}-{idx+1}",
                    "page_number": c.get("page_number") or 1,
                    "chapter": c.get("chapter") or topic or "Nội dung trích xuất",
                    "text": c.get("text_snippet") or "",
                    "content": c.get("text_snippet") or "",
                }
                for idx, c in enumerate(chunks)
            ]
            raw_qs = await generator.generate_questions_from_context(
                chunks=formatted_chunks,
                bloom_matrix=bloom_matrix,
                document_id=doc_id,
                chapter_name=topic or "Toàn bộ tài liệu",
                textbook_name=doc_name,
                pedagogical_prompt=topic or f"Sinh {count} câu hỏi bám sát giáo trình {doc_name}",
            )
            qs = raw_qs if isinstance(raw_qs, list) else (raw_qs or {}).get("questions") or []
            selected_qs = qs[:count]
            action = {
                "type": "preview_questions",
                "data": {
                    "questions": selected_qs,
                    "documentName": doc_name,
                    "documentId": doc_id,
                    "topic": topic or "Toàn bộ tài liệu",
                    "count": len(selected_qs),
                },
            } if selected_qs else None
            return {
                "result": {"documentName": doc_name, "count": len(selected_qs), "questions": selected_qs},
                "action": action,
                "rag_sources": [],
            }

        if name == "get_my_support_tickets":
            if not user_email and effective_user_id in ("", "guest-copilot"):
                return {"result": {"count": 0, "tickets": [], "note": "Người dùng chưa đăng nhập."}, "action": None, "rag_sources": []}
            limit = min(10, max(1, int(args.get("limit") or 5)))
            rows = _db_query(
                SUPPORT_DB,
                "SELECT ticket_code, category, priority, status, subject, created_at FROM support_tickets "
                "WHERE ( ? != '' AND LOWER(user_email) = ? ) OR ( ? != '' AND user_id = ? ) ORDER BY created_at DESC LIMIT ?",
                (user_email, user_email, effective_user_id, effective_user_id, limit),
            )
            return {"result": {"count": len(rows), "tickets": rows}, "action": None, "rag_sources": []}

        if name == "get_user_plan_and_quota":
            if not user_email and effective_user_id in ("", "guest-copilot"):
                return {"result": {"user": None, "quota": None, "note": "Người dùng chưa đăng nhập."}, "action": None, "rag_sources": []}
            u_rows = _db_query(
                AUTH_DB,
                "SELECT id, email, full_name, role, plan_tier, plan_expires_at FROM users "
                "WHERE ( ? != '' AND LOWER(email) = ? ) OR ( ? != '' AND id = ? ) LIMIT 1",
                (user_email, user_email, effective_user_id, effective_user_id),
            )
            uid = u_rows[0]["id"] if u_rows else effective_user_id
            q_rows = _db_query(PAYMENT_DB, "SELECT plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date FROM user_quotas WHERE user_id = ? LIMIT 1", (uid,))
            return {"result": {"user": u_rows[0] if u_rows else None, "quota": q_rows[0] if q_rows else None}, "action": None, "rag_sources": []}

        if name == "get_qgroup_and_forum_summary":
            ent = get_user_qgroup_entities(user_email) if user_email else {"friends": [], "channels": []}
            posts = get_recent_forum_posts(limit=min(10, max(1, int(args.get("limit") or 5))))
            return {
                "result": {
                    "friendsCount": len(ent["friends"]),
                    "channelsCount": len(ent["channels"]),
                    "recentPosts": posts,
                },
                "action": None,
                "rag_sources": [],
            }

        if name == "lookup_qgroup_contacts":
            if not user_email and effective_user_id in ("", "guest-copilot"):
                return {"result": {"friends": [], "channels": [], "note": "Người dùng chưa đăng nhập."}, "action": None, "rag_sources": []}
            q = str(args.get("query") or "").strip()
            if q:
                friends = find_matching_friends(user_email, q)
                channels = find_matching_channels(user_email, q)
            else:
                ent = get_user_qgroup_entities(user_email)
                friends = ent["friends"][:20]
                channels = ent["channels"][:15]
            result_obj: Dict[str, Any] = {
                "query": q,
                "friendsCount": len(friends),
                "friends": friends,
                "channelsCount": len(channels),
                "channels": channels,
            }
            if q and len(friends) >= 2:
                recent_fr = context.get("_recentQGroupFriend")
                if recent_fr and any(f.get("id") == recent_fr.get("id") for f in friends):
                    result_obj["recentMatch"] = recent_fr
                    result_obj["ambiguousWarning"] = (
                        f"Có {len(friends)} bạn trùng '{q}', nhưng vừa rồi Thầy đang tương tác với {recent_fr['name']} ({recent_fr['email']}, targetId={recent_fr['id']}). "
                        "Nếu gọi voice/nhắn tin tiếp thì dùng luôn người này; nếu hủy kết bạn thì chỉ cần hỏi xác nhận gọn 1 câu với người này."
                    )
                else:
                    result_obj["ambiguousWarning"] = (
                        f"Phát hiện {len(friends)} người bạn đều khớp '{q}'. "
                        "BẮT BUỘC hỏi lại Thầy đích danh họ tên + email trước khi gọi execute_virtual_hands!"
                    )
            return {"result": result_obj, "action": None, "rag_sources": []}

        if name == "search_system_lecturers":
            q = str(args.get("query") or "").strip()
            limit = min(15, max(1, int(args.get("limit") or 10)))
            if not q:
                return {"result": {"error": "MISSING_QUERY", "hint": "Cần cung cấp tên, khoa hoặc email giảng viên cần tìm."}, "action": None, "rag_sources": []}
            if not _has_backing_store(AUTH_DB):
                return {"result": {"count": 0, "lecturers": []}, "action": None, "rag_sources": []}

            raw_users = _db_query(
                AUTH_DB,
                "SELECT id, email, full_name, academic_title, faculty, department, university, role FROM users",
            )
            q_norm = _strip_accents(q)
            q_tokens = [t for t in re.split(r"\s+", q_norm) if t]

            friends_map: Dict[str, str] = {}
            outgoing_set = set()
            incoming_set = set()
            if user_email:
                ent = get_user_qgroup_entities(user_email)
                for fr in ent.get("friends") or []:
                    fe = str(fr.get("email") or "").strip().lower()
                    if fe:
                        friends_map[fe] = str(fr.get("id") or "")
                reqs = get_user_friend_and_group_requests(user_email, direction="all", include_processed=False)
                for out_r in reqs.get("outgoingFriendRequests") or []:
                    oe = str(out_r.get("targetEmail") or out_r.get("recipientEmail") or "").strip().lower()
                    if oe:
                        outgoing_set.add(oe)
                for in_r in reqs.get("incomingFriendRequests") or []:
                    ie = str(in_r.get("senderEmail") or "").strip().lower()
                    if ie:
                        incoming_set.add(ie)

            matched_lecturers: List[Dict[str, Any]] = []
            for u in raw_users:
                u_email = str(u.get("email") or "").strip().lower()
                if not u_email or (user_email and u_email == user_email):
                    continue
                hay = _strip_accents(
                    f"{u.get('academic_title') or ''} {u.get('full_name') or ''} {u_email} {u.get('department') or ''} {u.get('faculty') or ''} {u.get('university') or ''}"
                )
                if q_norm not in hay and not all(tok in hay for tok in q_tokens):
                    continue
                if u_email in friends_map:
                    f_status = "friends"
                elif u_email in outgoing_set:
                    f_status = "outgoing_pending"
                elif u_email in incoming_set:
                    f_status = "incoming_pending"
                else:
                    f_status = "none"
                matched_lecturers.append({
                    "fullName": str(u.get("full_name") or "").strip(),
                    "academicTitle": str(u.get("academic_title") or "").strip(),
                    "email": u_email,
                    "department": str(u.get("department") or "").strip(),
                    "faculty": str(u.get("faculty") or "").strip(),
                    "university": str(u.get("university") or "").strip(),
                    "friendshipStatus": f_status,
                    "targetId": friends_map.get(u_email) or None,
                })
                if len(matched_lecturers) >= limit:
                    break

            return {
                "result": {
                    "query": q,
                    "count": len(matched_lecturers),
                    "lecturers": matched_lecturers,
                    "note": (
                        "Đây là kết quả tìm giảng viên toàn hệ thống. Dùng `friendshipStatus` để phân biệt người đã kết bạn ('friends'), "
                        "đang chờ ('outgoing_pending'/'incoming_pending'), hoặc chưa kết bạn ('none' - có thể gợi ý gửi lời mời kết bạn)."
                    ),
                },
                "action": None,
                "rag_sources": [],
            }

        if name == "list_forum_posts":
            q = str(args.get("query") or "").strip()
            limit = min(15, max(1, int(args.get("limit") or 8)))
            posts = get_recent_forum_posts(limit=limit, query=q)
            return {"result": {"query": q, "count": len(posts), "posts": posts}, "action": None, "rag_sources": []}

        if name == "list_friend_requests":
            if not user_email and effective_user_id in ("", "guest-copilot"):
                return {"result": {"incomingFriendRequests": [], "outgoingFriendRequests": [], "incomingGroupInvitations": [], "outgoingGroupInvitations": [], "note": "Người dùng chưa đăng nhập."}, "action": None, "rag_sources": []}
            direction = str(args.get("direction") or "all").strip().lower()
            include_processed = bool(args.get("include_processed", False))
            res_reqs = get_user_friend_and_group_requests(
                user_email=user_email,
                direction=direction,
                include_processed=include_processed,
            )
            return {"result": res_reqs, "action": None, "rag_sources": []}

        if name == "get_qgroup_messages":
            if not user_email and effective_user_id in ("", "guest-copilot"):
                return {"result": {"messages": [], "note": "Người dùng chưa đăng nhập."}, "action": None, "rag_sources": []}
            target_id = str(args.get("targetId") or "").strip()
            target_name = str(args.get("targetName") or "").strip()
            limit = min(40, max(1, int(args.get("limit") or 15)))
            # Chốt chống đoán mò khi người dùng chỉ nói tên ngắn trùng lặp (vd 'bạn Hiệu') mà chưa có ngữ cảnh vừa chọn
            if user_email and not context.get("_recentQGroupFriend"):
                kw = _extract_person_keyword(user_message) or target_name
                if kw:
                    fr_matches = find_matching_friends(user_email, kw)
                    if len(fr_matches) >= 2:
                        norm_msg = _strip_accents(user_message or "")
                        exact_in_msg = [
                            m for m in fr_matches
                            if (_strip_accents(m["email"]) in norm_msg) or (_strip_accents(m["name"]) in norm_msg)
                        ]
                        if len(exact_in_msg) != 1:
                            cand_desc = "; ".join(f"{m['name']} ({m['email']}, targetId={m['id']})" for m in fr_matches)
                            return {
                                "result": {
                                    "error": "AMBIGUOUS_FRIEND_TARGET",
                                    "matches": fr_matches,
                                    "hint": f"Có {len(fr_matches)} bạn bè khớp '{kw}': {cand_desc}. Hãy hỏi lại Thầy muốn đọc tin nhắn của ai (nêu rõ họ tên & email).",
                                },
                                "action": None,
                                "rag_sources": [],
                            }
            msg_res = get_qgroup_room_messages(
                user_email=user_email,
                target_id=target_id,
                target_name=target_name,
                limit=limit,
            )
            return {"result": msg_res, "action": None, "rag_sources": []}

        if name == "lookup_ui_addresses":
            q = str(args.get("query") or "").strip()
            scr = str(args.get("screen") or "").strip()
            limit = min(50, max(1, int(args.get("limit") or 30)))
            res_ui = lookup_ui_addresses(query=q, screen=scr, limit=limit)
            return {"result": res_ui, "action": None, "rag_sources": []}

        if name == "search_chat_history":
            return {
                "result": search_chat_history_tool(
                    user_id=effective_user_id or "guest-copilot",
                    query=str(args.get("query") or ""),
                    limit=int(args.get("limit") or 8),
                ),
                "action": None,
                "rag_sources": [],
            }

        if name == "save_user_memory":
            return {
                "result": save_user_memory_tool(
                    user_id=effective_user_id or "guest-copilot",
                    note=args.get("note"),
                    subject=args.get("subject"),
                    pedagogical_style=args.get("pedagogical_style"),
                    preferred_difficulty=args.get("preferred_difficulty"),
                    preferred_bloom_ratio=args.get("preferred_bloom_ratio")
                    if isinstance(args.get("preferred_bloom_ratio"), dict)
                    else None,
                ),
                "action": None,
                "rag_sources": [],
            }

        if name == "forget_user_memory":
            return {
                "result": forget_user_memory_tool(
                    user_id=effective_user_id or "guest-copilot",
                    query=args.get("query"),
                    reset_style=bool(args.get("reset_style", False)),
                ),
                "action": None,
                "rag_sources": [],
            }

        if name == "inspect_saved_exam":
            exam_id = str(args.get("examId") or args.get("exam_id") or "").strip()
            title_q = str(args.get("title") or "").strip()
            limit = min(50, max(1, int(args.get("limit") or 20)))
            if not exam_id and not title_q:
                return {"result": {"error": "Thiếu examId hoặc title.", "hint": "Gọi list_saved_exams trước để lấy ID hoặc tiêu đề đề thi."}, "action": None, "rag_sources": []}

            prof = _resolve_verified_user_profile(effective_user_id, user_email, context)
            owner_ids = [oid.lower() for oid in prof["owner_ids"]]
            owner_filter_sql = ""
            owner_params: List[Any] = []
            if owner_ids and prof["role"] != "admin":
                ph = ",".join("?" for _ in owner_ids)
                owner_filter_sql = f" AND LOWER(user_id) IN ({ph})"
                owner_params = owner_ids

            if exam_id:
                exam_rows = _db_query(
                    EXAM_DB,
                    f"SELECT id, user_id, title, subject, faculty, university, duration_minutes, exam_codes, selected_question_ids, questions_snapshot, format, created_at FROM exams WHERE id = ?{owner_filter_sql} LIMIT 1",
                    tuple([exam_id] + owner_params),
                )
            else:
                kw = f"%{title_q.lower()}%"
                exam_rows = _db_query(
                    EXAM_DB,
                    f"SELECT id, user_id, title, subject, faculty, university, duration_minutes, exam_codes, selected_question_ids, questions_snapshot, format, created_at "
                    f"FROM exams WHERE (LOWER(title) LIKE ? OR LOWER(subject) LIKE ?){owner_filter_sql} ORDER BY created_at DESC LIMIT 5",
                    tuple([kw, kw] + owner_params),
                )

            if not exam_rows:
                return {"result": {"error": f"Không tìm thấy đề thi khớp '{exam_id or title_q}'.", "hint": "Gọi list_saved_exams để xem danh sách đề thi hiện có."}, "action": None, "rag_sources": []}

            ex = exam_rows[0]
            try:
                exam_codes = json.loads(ex["exam_codes"]) if isinstance(ex.get("exam_codes"), str) else (ex.get("exam_codes") or [])
            except Exception:
                exam_codes = []
            try:
                q_ids = json.loads(ex["selected_question_ids"]) if isinstance(ex.get("selected_question_ids"), str) else (ex.get("selected_question_ids") or [])
            except Exception:
                q_ids = []

            detailed_questions: List[Dict[str, Any]] = []
            if q_ids:
                subset_ids = [str(qid) for qid in q_ids[:limit] if qid]
                if subset_ids:
                    placeholders = ",".join("?" for _ in subset_ids)
                    q_rows = _db_query(
                        EXAM_DB,
                        f"SELECT id, textbook_name, chapter, bloom_level, question_text, options, correct_answer_id, explanation FROM questions WHERE id IN ({placeholders})",
                        tuple(subset_ids),
                    )
                    q_map = {}
                    for r in q_rows:
                        if isinstance(r.get("options"), str):
                            try:
                                r["options"] = json.loads(r["options"])
                            except Exception:
                                pass
                        q_map[r["id"]] = r
                    detailed_questions = [q_map[qid] for qid in subset_ids if qid in q_map]
            if not detailed_questions and ex.get("questions_snapshot"):
                try:
                    snap = json.loads(ex["questions_snapshot"]) if isinstance(ex["questions_snapshot"], str) else ex["questions_snapshot"]
                    if isinstance(snap, list):
                        detailed_questions = snap[:limit]
                except Exception:
                    pass

            variant_rows = _db_query(
                EXAM_DB,
                "SELECT exam_code, question_sequence, answer_keys FROM exam_variants WHERE exam_id = ? ORDER BY exam_code ASC LIMIT 6",
                (ex["id"],),
            )
            answer_keys_preview: List[Dict[str, Any]] = []
            variant_codes: List[str] = []
            for idx_v, vr in enumerate(variant_rows):
                variant_codes.append(str(vr.get("exam_code") or ""))
                if idx_v == 0:
                    raw_ak = vr.get("answer_keys")
                    try:
                        parsed_ak = json.loads(raw_ak) if isinstance(raw_ak, str) else (raw_ak or [])
                    except Exception:
                        parsed_ak = []
                    if isinstance(parsed_ak, list):
                        answer_keys_preview = parsed_ak[:limit]

            inspect_res: Dict[str, Any] = {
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
                    "selectedQuestionIds": q_ids[:limit],
                },
                "questions": detailed_questions,
                "answerKeys": answer_keys_preview,
            }
            if len(exam_rows) > 1:
                inspect_res["otherMatches"] = [
                    {"id": r["id"], "title": r["title"], "subject": r["subject"], "createdAt": r.get("created_at")}
                    for r in exam_rows[1:]
                ]
            if not detailed_questions and answer_keys_preview:
                inspect_res["note"] = "Đề thi lưu danh sách mã câu hỏi và đáp án/giải thích trong exam_variants; nội dung câu hỏi chi tiết không lưu riêng trong bảng questions."
            return {"result": inspect_res, "action": None, "rag_sources": []}

        if name == "search_system_knowledge":
            q = str(args.get("query") or user_message or "").strip()
            scr = str(args.get("screen") or "").strip() or None
            dtype = str(args.get("doc_type") or "").strip() or None
            top_k = min(10, max(1, int(args.get("top_k") or 4)))
            sys_out = await async_query_system_knowledge(query=q, top_k=top_k, screen=scr, doc_type=dtype)
            return {"result": sys_out, "action": None, "rag_sources": []}

        if name == "search_web":
            q = str(args.get("query") or user_message or "").strip()
            max_res = int(args.get("max_results") or 5)
            search_out = await run_external_web_search(query=q, generator=generator, max_results=max_res)
            return {"result": search_out, "action": None, "rag_sources": []}

        if name == "get_platform_metrics":
            prof = _resolve_verified_user_profile(effective_user_id, user_email, context)
            if prof.get("role") != "admin":
                return {
                    "result": {
                        "error": "FORBIDDEN_ADMIN_ONLY",
                        "role": prof.get("role") or "lecturer",
                        "hint": (
                            "Tài khoản hiện tại là Giảng viên, KHÔNG có quyền Quản trị viên (Admin) nên bị từ chối xem "
                            "thống kê nội bộ toàn hệ thống (số lượng tài khoản, tổng đề thi, tổng giáo trình). "
                            "Hãy báo thẳng từ chối theo phân quyền RBAC và tuyệt đối không tự nêu số liệu thống kê."
                        ),
                    },
                    "action": None,
                    "rag_sources": [],
                }
            m_type = str(args.get("metric_type") or "system_overview").strip().lower()
            metrics: Dict[str, Any] = {"metric_type": m_type}
            if m_type in ("documents", "system_overview"):
                doc_stats = _db_query(DOCS_DB, "SELECT count(*) as total_docs, coalesce(sum(total_pages), 0) as total_pages, coalesce(sum(chapters_count), 0) as total_chapters FROM documents")
                chunk_stats = _db_query(DOCS_DB, "SELECT count(*) as total_chunks FROM document_chunks")
                metrics["documents"] = {
                    "total_documents": doc_stats[0]["total_docs"] if doc_stats else 0,
                    "total_pages": doc_stats[0]["total_pages"] if doc_stats else 0,
                    "total_chapters": doc_stats[0]["total_chapters"] if doc_stats else 0,
                    "total_chunks_indexed": chunk_stats[0]["total_chunks"] if chunk_stats else 0,
                }
            if m_type in ("users", "system_overview"):
                user_stats = _db_query(AUTH_DB, "SELECT count(*) as total_users, count(case when role in ('lecturer', 'teacher') then 1 end) as total_lecturers, count(case when role = 'student' then 1 end) as total_students, count(case when role = 'admin' then 1 end) as total_admins FROM users")
                metrics["users"] = {
                    "total_users": user_stats[0]["total_users"] if user_stats else 0,
                    "total_lecturers": user_stats[0]["total_lecturers"] if user_stats else 0,
                    "total_students": user_stats[0]["total_students"] if user_stats else 0,
                    "total_admins": user_stats[0]["total_admins"] if user_stats else 0,
                }
            if m_type in ("exams", "system_overview"):
                exam_stats = _db_query(EXAM_DB, "SELECT count(*) as total_exams FROM exams")
                q_stats = _db_query(EXAM_DB, "SELECT count(*) as total_questions FROM questions")
                metrics["exams"] = {
                    "total_exams": exam_stats[0]["total_exams"] if exam_stats else 0,
                    "total_questions": q_stats[0]["total_questions"] if q_stats else 0,
                }
            return {
                "result": metrics,
                "action": {
                    "type": "DISPLAY_METRIC_CARD",
                    "data": metrics,
                    "payload": metrics,
                },
                "rag_sources": []
            }

        # ── WRITE / ACTION TOOLS ──
        if name == "propose_exam_blueprint":
            data = {
                "documentId": str(args.get("documentId") or context.get("documentId") or ""),
                "documentName": str(args.get("documentName") or context.get("documentName") or "Giáo trình QuizGen AI"),
                "chapter": str(args.get("chapter") or "Toàn bộ giáo trình"),
                "questionCount": int(args.get("questionCount") or 20),
                "bloomRatio": {
                    "know": int(args.get("know") or 30),
                    "understand": int(args.get("understand") or 40),
                    "apply": int(args.get("apply") or 20),
                    "analyze": int(args.get("analyze") or 10),
                },
            }
            return {"result": {"status": "card_prepared", "cardType": "exam_blueprint"}, "action": {"type": "exam_blueprint", "data": data}, "rag_sources": []}

        if name == "prepare_exam_import":
            raw_qs = args.get("questions")
            qs = list(raw_qs) if raw_qs is not None and not isinstance(raw_qs, (str, bytes, dict)) and hasattr(raw_qs, "__iter__") else []
            if len(qs) == 0:
                return {"result": {"error": "Danh sách questions rỗng.", "hint": "Hãy truyền ít nhất 1 câu hỏi đầy đủ question, options, correctAnswerId."}, "action": None, "rag_sources": []}
            data = {
                "title": str(args.get("title") or "Bộ Đề Thi Quanta AI Khởi Tạo"),
                "targetScreen": str(args.get("targetScreen") or "bank"),
                "autoExecute": bool(args.get("autoExecute", False)),
                "questions": qs,
            }
            data = apply_safe_action_gating("import_exam", data, user_message)
            return {"result": {"status": "card_prepared", "cardType": "import_exam", "questionCount": len(qs), "autoExecute": data["autoExecute"]}, "action": {"type": "import_exam", "data": data}, "rag_sources": []}

        if name == "patch_question":
            qid = str(args.get("questionId") or "").strip()
            if not qid:
                return {"result": {"error": "Thiếu questionId", "hint": "Lấy questionId từ activeQuestion trong ngữ cảnh hoặc search_question_bank."}, "action": None, "rag_sources": []}
            patch_obj = {k: args[k] for k in ("question", "options", "correctAnswerId", "explanation", "bloomLevel") if k in args and args[k] is not None}
            data = {
                "questionId": qid,
                "diffSummary": str(args.get("diffSummary") or "Tinh chỉnh câu hỏi theo yêu cầu"),
                "autoExecute": bool(args.get("autoExecute", False)),
                "patch": patch_obj,
            }
            data = apply_safe_action_gating("patch_question", data, user_message)
            return {"result": {"status": "card_prepared", "cardType": "patch_question", "autoExecute": data["autoExecute"]}, "action": {"type": "patch_question", "data": data}, "rag_sources": []}

        if name == "export_questions_docx":
            prof = _resolve_verified_user_profile(effective_user_id, user_email, context)
            raw_qs = args.get("questions")
            qs = list(raw_qs) if raw_qs is not None and not isinstance(raw_qs, (str, bytes, dict)) and hasattr(raw_qs, "__iter__") else []
            use_workspace = bool(args.get("useWorkspace"))
            target_exam_id = str(args.get("examId") or args.get("exam_id") or "").strip()
            current_screen = str(context.get("currentScreen") or "").strip().lower()

            # Nạp bộ câu hỏi thật từ Workspace (context.workspaceQuestions hoặc exam.db user_workspace_syncs)
            ws_qs: List[Any] = []
            ws_meta: Dict[str, Any] = dict(context.get("workspaceExamMeta") or {})
            ctx_ws = context.get("workspaceQuestions")
            if isinstance(ctx_ws, list) and len(ctx_ws) > 0:
                ws_qs = ctx_ws
            elif prof["owner_ids"] and _has_backing_store(EXAM_DB):
                try:
                    owner_lowers = [oid.lower() for oid in prof["owner_ids"] if oid != "guest-copilot"]
                    if owner_lowers:
                        ph = ",".join("?" for _ in owner_lowers)
                        ws_rows = _db_query(
                            EXAM_DB,
                            f"SELECT questions_json, exam_meta_json FROM user_workspace_syncs WHERE LOWER(user_id) IN ({ph}) ORDER BY updated_at_ms DESC LIMIT 1",
                            tuple(owner_lowers),
                        )
                        if ws_rows:
                            raw_ws_q = ws_rows[0].get("questions_json")
                            if isinstance(raw_ws_q, str) and raw_ws_q.strip():
                                parsed_ws = json.loads(raw_ws_q)
                                if isinstance(parsed_ws, list) and parsed_ws:
                                    ws_qs = parsed_ws
                            raw_meta = ws_rows[0].get("exam_meta_json")
                            if isinstance(raw_meta, str) and raw_meta.strip() and not ws_meta:
                                parsed_meta = json.loads(raw_meta)
                                if isinstance(parsed_meta, dict):
                                    ws_meta = parsed_meta
                except Exception as ws_err:
                    print(f"[EXPORT] Warning reading workspace sync: {ws_err}")

            # Nạp đề thi theo examId nếu được chỉ định
            exam_db_qs: List[Any] = []
            if target_exam_id:
                loaded_ex = _load_saved_exam_questions(prof, exam_id=target_exam_id)
                exam_db_qs = loaded_ex["questions"]
                if loaded_ex["meta"] and not ws_meta:
                    ws_meta = loaded_ex["meta"]

            # Ưu tiên dữ liệu thật từ examId hoặc Workspace khi đang ở Bước 3/4 hoặc model truyền rỗng/bịa 1-2 câu mẫu
            # Tuy nhiên nếu LLM đã truyền danh sách câu hỏi từ kết quả lọc (useWorkspace không bật) thì KHÔNG tự ý ghi đè bằng ws_qs.
            has_explicit_qs = len(qs) > 0
            is_filtered_export = bool(
                re.search(
                    r"(?:nhận\s*biết|thông\s*hiểu|vận\s*dụng|phân\s*tích|\blọc\b|tìm\s+câu\s*hỏi|theo\s+chủ\s*đề|tìm\s+các\s+câu)",
                    user_message or "",
                    re.IGNORECASE,
                )
            )
            if exam_db_qs:
                qs = exam_db_qs
            elif ws_qs and (
                use_workspace
                or not has_explicit_qs
                or (
                    current_screen in ("review", "bank")
                    and not is_filtered_export
                    and len(qs) <= 3
                    and len(ws_qs) > len(qs)
                )
            ):
                qs = ws_qs

            # Nếu vẫn rỗng, tự động quét ngược lịch sử chat trong DB để bóc tách câu hỏi (1-Click Harvester)
            if len(qs) == 0:
                try:
                    target_uids = [u for u in (effective_user_id, user_email) if u and u != "guest-copilot"]
                    # Hỗ trợ guest-copilot tự bóc tách câu hỏi đã sinh trong phiên chat
                    if not target_uids and effective_user_id:
                        target_uids = [effective_user_id]
                    if target_uids:
                        ai_db_path = os.path.join(SERVICES_ROOT, "ai-service/data/ai.db")
                        if _has_backing_store(ai_db_path):
                            placeholders = ",".join("?" for _ in target_uids)
                            db_qs = _db_query(
                                ai_db_path,
                                f"SELECT content, actions FROM copilot_messages WHERE user_id IN ({placeholders}) AND role = 'assistant' ORDER BY created_at DESC LIMIT 10",
                                tuple(target_uids),
                            )
                            # Pass 1: Ưu tiên bóc tách từ payload actions có cấu trúc (chuẩn nhất, đầy đủ metadata & options)
                            for row in db_qs:
                                raw_acts = row.get("actions")
                                if raw_acts:
                                    if isinstance(raw_acts, str):
                                        try:
                                            raw_acts = json.loads(raw_acts)
                                        except Exception:
                                            raw_acts = None
                                    if isinstance(raw_acts, dict):
                                        raw_acts = [raw_acts]
                                    if isinstance(raw_acts, list):
                                        for act in raw_acts:
                                            if not isinstance(act, dict):
                                                continue
                                            act_data = act.get("data") if isinstance(act.get("data"), dict) else act
                                            act_qs = act_data.get("questions")
                                            if isinstance(act_qs, list) and len(act_qs) > 0:
                                                qs = act_qs
                                                break
                                if qs:
                                    break

                            # Pass 2: Nếu không có actions, fallback bóc tách từ nội dung văn bản chat (chọn lượt có bộ câu hỏi đầy đủ nhất)
                            if not qs:
                                candidate_harvests = []
                                for row in db_qs:
                                    harvested = extract_questions_from_chat_text(row.get("content") or "")
                                    if harvested:
                                        candidate_harvests.append(harvested)
                                if candidate_harvests:
                                    qs = max(candidate_harvests, key=len)
                except Exception as h_err:
                    print(f"[HARVESTER] Warning harvesting questions from history: {h_err}")

            if len(qs) == 0:
                return {"result": {"error": "Không có câu hỏi nào để xuất Word.", "hint": "Hãy truyền danh sách questions đầy đủ hoặc sinh câu hỏi trước."}, "action": None, "rag_sources": []}

            # Chuẩn hóa danh sách câu hỏi và phương án để đảm bảo tương thích 100% với exam-service & fallback
            qs = _normalize_questions_for_export(qs)
            if len(qs) == 0:
                return {"result": {"error": "Nội dung câu hỏi không hợp lệ.", "hint": "Vui lòng kiểm tra lại cấu trúc câu hỏi."}, "action": None, "rag_sources": []}

            title = str(args.get("title") or ws_meta.get("examTitle") or "Đề Thi Quanta Copilot")
            fmt = str(args.get("format") or "").strip().lower()
            if not fmt or fmt not in ("docx", "pdf", "zip", "bundle"):
                u_msg = re.sub(r"\.(?:pdf|docx?|pptx?|txt|md|xlsx?|zip)\b", "", (user_message or "").lower())
                if "pdf" in u_msg:
                    fmt = "pdf"
                elif any(k in u_msg for k in ("zip", "bundle", "gói khảo thí", "gói quizgen")):
                    fmt = "bundle"
                else:
                    fmt = "docx"

            export_meta = None
            exam_service_url = os.getenv("EXAM_SERVICE_URL", "http://127.0.0.1:8005").rstrip("/")

            # Quanta nắm quyền điều khiển: Triệu hồi trực tiếp công cụ khảo thí chính quy từ exam-service
            try:
                import httpx
                subj_val = str(args.get("subject") or ws_meta.get("subjectName") or context.get("documentName") or "Đề thi trắc nghiệm Quanta")
                univ_val = str(ws_meta.get("universityName") or prof["university"] or "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM")
                fac_val = str(ws_meta.get("facultyName") or prof["faculty"] or "Khoa Công nghệ Thông tin")
                dur_val = int(args.get("duration") or ws_meta.get("examDuration") or 60)
                export_payload = {
                    "examTitle": title,
                    "title": title,
                    "subjectName": subj_val,
                    "subject": subj_val,
                    "format": fmt,
                    "questions": qs,
                    "universityName": univ_val,
                    "facultyName": fac_val,
                    "durationMinutes": dur_val,
                    "examCode": str(args.get("exam_code") or ws_meta.get("activeExamCode") or "101"),
                    "includeAnswerKey": True,
                    "includeExplanation": bool(args.get("include_explanation") or False),
                    "includeOmrSheet": bool(ws_meta.get("includeOmrDefault", True)),
                }
                headers = {"Content-Type": "application/json"}
                if effective_user_id:
                    headers["X-User-Id"] = effective_user_id
                if user_email:
                    headers["X-User-Email"] = user_email

                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(f"{exam_service_url}/exams/export", json=export_payload, headers=headers)
                    if resp.status_code == 200 and resp.content:
                        disp = resp.headers.get("content-disposition", "")
                        file_name = None
                        if "filename=" in disp:
                            file_name = disp.split("filename=")[-1].strip('"\' ')
                        if not file_name:
                            ext = ".pdf" if fmt == "pdf" else (".zip" if fmt in ("zip", "bundle") else ".docx")
                            file_name = f"{slugify_vietnamese_filename(title)}{ext}"

                        disk_name = f"{uuid.uuid4().hex[:12]}_{file_name}"
                        os.makedirs(CHAT_EXPORTS_DIR, exist_ok=True)
                        file_path = os.path.join(CHAT_EXPORTS_DIR, disk_name)
                        await asyncio.to_thread(_write_bytes_sync, file_path, resp.content)

                        export_meta = {
                            "fileName": file_name,
                            "diskName": disk_name,
                            "sizeBytes": len(resp.content),
                            "downloadUrl": f"/api/v1/ai/chat/exports/{disk_name}",
                            "questionCount": len(qs),
                            "format": fmt,
                            "source": "exam_service",
                        }
            except Exception as ex_err:
                print(f"[COPILOT-TOOL] exam-service export exception: {ex_err}, falling back to local exporter")

            if not export_meta:
                requested_fmt = fmt
                export_meta = save_questions_docx_file(title, qs)
                export_meta["source"] = "local_fallback"
                export_meta["format"] = "docx"
                if requested_fmt != "docx":
                    export_meta["fallbackWarning"] = f"Dịch vụ xuất {requested_fmt.upper()} tạm gián đoạn nên hệ thống xuất dự phòng file Word (.docx)."

            action_data = {
                "title": title,
                "fileName": export_meta["fileName"],
                "downloadUrl": export_meta["downloadUrl"],
                "questionCount": export_meta["questionCount"],
                "questions": qs,
                "format": export_meta.get("format", "docx"),
                "source": export_meta.get("source", "exam_service"),
            }
            return {
                "result": {
                    "status": "docx_ready",
                    **export_meta,
                    "provider": "exam-service (Official Platform Tool)" if export_meta.get("source") == "exam_service" else "local_fallback",
                },
                "action": {"type": "export_docx", "data": action_data},
                "rag_sources": [],
            }

        if name == "prepare_support_ticket":
            raw_msg_clean = re.sub(
                r"(?:tạo|lập|soạn|viết|gửi|ngay|luôn|giúp|hộ|giùm|dùm|vui\s*lòng|cho\s*(?:mình|tôi|anh|em)|mình|tôi|anh|em|bạn|"
                r"một|cái|phiếu\s*hỗ\s*trợ|ticket\s*hỗ\s*trợ|support\s*ticket|ticket|"
                r"rồi|tự|bấm|nhấn|click|nút|vào|cần|hỗ\s*trợ|gửi\s*đi|đừng\s*hỏi\s*lại|đi|với|nhé|nha|ạ|\b\d+\b)",
                " ",
                (user_message or "").lower(),
                flags=re.IGNORECASE,
            )
            raw_msg_clean = re.sub(r"[^a-zA-Z0-9À-ỹ]+", " ", raw_msg_clean).strip()
            has_concrete_topic = bool(
                re.search(
                    r"(?:lỗi|hỏng|không\s*(?:bấm|tải|mở|đăng|xuất|sinh|gửi|chạy)|treo|chậm|lag|crash|"
                    r"thanh\s*toán|hóa\s*đơn|vietqr|payos|chuyển\s*khoản|nạp|kích\s*hoạt|gói\s*(?:pro|enterprise|free)|"
                    r"hạn\s*mức|token|quota|qti|omr|pdf|word|docx|đăng\s*nhập|mật\s*khẩu|ocr|rag|font|bảo\s*trì)",
                    user_message or "",
                    re.IGNORECASE,
                )
            )
            if not has_concrete_topic and len(raw_msg_clean) < 10:
                return {
                    "result": {
                        "error": "MISSING_ISSUE_DETAILS",
                        "hint": (
                            "Người dùng chưa mô tả cụ thể lỗi hoặc yêu cầu hỗ trợ là gì (lỗi hệ thống, thanh toán, hay chuyên môn). "
                            "Tuyệt đối KHÔNG được tự bịa lý do (ví dụ tự bịa nâng hạn mức hay lỗi giả)! "
                            "Hãy hỏi ngắn gọn xem Thầy/Cô đang gặp sự cố gì để em điền đúng nội dung Phiếu Hỗ Trợ."
                        ),
                    },
                    "action": None,
                    "rag_sources": [],
                }
            data = {
                "title": str(args.get("title") or "Yêu cầu hỗ trợ kỹ thuật"),
                "category": str(args.get("category") or "system_bug"),
                "description": str(args.get("description") or user_message),
                "autoSubmit": bool(args.get("autoSubmit", False)),
            }
            data = apply_safe_action_gating("support_ticket", data, user_message)
            instruction_note = (
                "Đã kích hoạt autoSubmit: Phiếu hỗ trợ đã được gửi trực tiếp tới Ban Quản Trị."
                if data["autoSubmit"]
                else "Phiếu hỗ trợ đã được soạn sẵn và hiển thị dưới dạng thẻ tương tác ở bên dưới nhưng CHƯA GỬI (autoSubmit=False). Quanta TUYỆT ĐỐI KHÔNG được nói là đã gửi thành công hay đã gửi tới Ban Quản Trị, mà PHẢI nói rõ: 'Dạ em đã soạn sẵn phiếu hỗ trợ ở bên dưới. Thầy vui lòng kiểm tra nội dung và bấm nút \"Gửi Ticket\" để chuyển cho Ban Quản trị nhé ạ!'."
            )
            return {
                "result": {
                    "status": "card_prepared",
                    "cardType": "support_ticket",
                    "autoSubmit": data["autoSubmit"],
                    "instruction": instruction_note,
                },
                "action": {"type": "support_ticket", "data": data},
                "rag_sources": [],
            }

        if name == "navigate_screen":
            data = {
                "targetScreen": str(args.get("targetScreen") or "dashboard"),
                "label": str(args.get("label") or "Chuyển màn hình"),
            }
            return {"result": {"status": "card_prepared", "cardType": "navigate"}, "action": {"type": "navigate", "data": data}, "rag_sources": []}

        if name == "execute_virtual_hands":
            target_screen = str(args.get("targetScreen") or "dashboard")
            intent_summary = str(args.get("intentSummary") or "Quanta đang thao tác giao diện...")
            action_type = str(args.get("actionType") or "click")
            target_name = str(args.get("targetName") or "")
            payload = args.get("payload") or {}
            if not isinstance(payload, dict):
                payload = {}

            validation_err = validate_virtual_hands_call(
                action_type=action_type,
                target_name=target_name,
                payload=payload,
                user_message=user_message,
                ctx=context,
                target_screen=target_screen,
            )
            if validation_err:
                return {"result": validation_err, "action": None, "rag_sources": []}

            if action_type == "broadcast_qgroup_message" or (
                action_type == "send_qgroup_message" and str(payload.get("scope") or "").lower() in ("all", "all_friends", "all_groups")
            ):
                prof = _resolve_verified_user_profile(effective_user_id, user_email, context)
                verified_email = prof["email"] or user_email
                msg_text = str(payload.get("message") or payload.get("text") or payload.get("content") or "").strip()
                scope = str(payload.get("scope") or "all").strip().lower()
                ent = get_user_qgroup_entities(verified_email) if verified_email else {"friends": [], "channels": []}
                targets: List[Dict[str, str]] = []
                seen_ids = set()
                if scope in ("all", "all_friends", "friends"):
                    for f in ent.get("friends") or []:
                        fid = str(f.get("id") or "")
                        if fid and fid not in seen_ids:
                            seen_ids.add(fid)
                            targets.append({"id": fid, "email": str(f.get("email") or ""), "name": str(f.get("name") or fid)})
                if scope in ("all", "all_groups", "groups"):
                    for ch in ent.get("channels") or []:
                        cid = str(ch.get("id") or "")
                        if cid and cid not in seen_ids:
                            seen_ids.add(cid)
                            targets.append({"id": cid, "email": "", "name": str(ch.get("name") or cid)})
                if not targets:
                    return {
                        "result": {
                            "error": "NO_QGROUP_RECIPIENTS",
                            "hint": "Không tìm thấy bạn bè hoặc nhóm Q-Group nào trong danh bạ của tài khoản hiện tại để gửi tin nhắn.",
                        },
                        "action": None,
                        "rag_sources": [],
                    }
                batch_actions = [
                    {
                        "type": "virtual_hands",
                        "data": {
                            "targetScreen": "qgroup",
                            "intentSummary": f"Nhắn tin Q-Group tới {t['name']}",
                            "actionType": "send_qgroup_message",
                            "targetName": t["name"],
                            "payload": {
                                "targetId": t["id"],
                                "targetEmail": t["email"],
                                "targetName": t["name"],
                                "message": msg_text,
                            },
                        },
                    }
                    for t in targets
                ]
                return {
                    "result": {
                        "status": "broadcast_dispatched",
                        "scope": scope,
                        "recipientCount": len(batch_actions),
                        "recipients": [t["name"] for t in targets],
                    },
                    "action": None,
                    "actions": batch_actions,
                    "rag_sources": [],
                }

            if (
                action_type == "send_qgroup_message"
                and (
                    payload.get("examId")
                    or payload.get("examTitle")
                    or re.search(
                        r"(?:gửi|chuyển|đính\s*kèm).*?(?:file\s*đề|tệp\s*đề|bộ\s*đề|đề\s*thi|đề\s*mới\s*nhất)",
                        user_message or "",
                        re.IGNORECASE,
                    )
                )
                and not str(payload.get("scope") or "").strip()
            ):
                action_type = "send_qgroup_exam"

            if action_type == "send_qgroup_exam":
                prof = _resolve_verified_user_profile(effective_user_id, user_email, context)
                ex_id = str(payload.get("examId") or payload.get("exam_id") or "").strip()
                ex_title = str(payload.get("examTitle") or "").strip()
                loaded = _load_saved_exam_questions(
                    prof,
                    exam_id=ex_id,
                    exam_title=ex_title,
                    fallback_latest=not (ex_id or ex_title),
                )
                ex_row = loaded["exam"]
                ex_qs = _normalize_questions_for_export(loaded["questions"])
                if not ex_row or not ex_qs:
                    return {
                        "result": {
                            "error": "EXAM_NOT_FOUND",
                            "hint": "Không tìm thấy đề thi đã lưu có đủ câu hỏi trong Ngân hàng đề để xuất và gửi sang Q-Group. Hãy báo trung thực cho Thầy/Cô.",
                        },
                        "action": None,
                        "rag_sources": [],
                    }
                req_fmt = str(payload.get("format") or "docx").strip().lower()
                if req_fmt not in ("docx", "pdf"):
                    req_fmt = "pdf" if re.search(r"\bpdf\b", user_message or "", re.IGNORECASE) else "docx"
                payload = {
                    **payload,
                    "examId": ex_row["id"],
                    "examTitle": ex_row.get("title") or "Đề thi QuizGen AI",
                    "examSubject": ex_row.get("subject") or ex_row.get("title") or "Đề thi trắc nghiệm",
                    "format": req_fmt,
                    "questions": ex_qs,
                    "message": str(payload.get("message") or "").strip()
                    or f"Gửi đồng nghiệp tệp đề thi: {ex_row.get('title') or ex_row.get('subject')} ({len(ex_qs)} câu)",
                }

            if action_type in ("post_forum", "edit_post"):
                cleaned_payload = dict(payload)
                for text_key in ("title", "content"):
                    raw_val = cleaned_payload.get(text_key)
                    if isinstance(raw_val, str) and "$IMAGE_" in raw_val:
                        cleaned_payload[text_key] = re.sub(
                            r"!\[[^\]]*\]\(\$IMAGE_\d+\$\)|\$IMAGE_\d+\$",
                            "",
                            raw_val,
                        ).strip()
                if action_type == "post_forum":
                    img_val = str(cleaned_payload.get("imageUrl") or cleaned_payload.get("image_url") or "").strip()
                    if not img_val or "$IMAGE_" in img_val:
                        chat_atts = (context or {}).get("_chatAttachments") or []
                        for att in chat_atts:
                            if not isinstance(att, dict):
                                continue
                            mime = str(att.get("mimeType") or "").lower()
                            candidate_url = str(att.get("url") or att.get("data") or "").strip()
                            if candidate_url and (mime.startswith("image/") or candidate_url.startswith("data:image/")):
                                img_val = candidate_url
                                break
                    if img_val and "$IMAGE_" not in img_val:
                        cleaned_payload["imageUrl"] = img_val
                payload = cleaned_payload

            action_data = {
                "targetScreen": target_screen,
                "intentSummary": intent_summary,
                "actionType": action_type,
                "targetName": target_name,
                "payload": payload,
            }
            return {
                "result": {
                    "status": "virtual_hands_dispatched",
                    "targetScreen": target_screen,
                    "intentSummary": intent_summary,
                    "actionType": action_type,
                    "targetName": target_name,
                },
                "action": {"type": "virtual_hands", "data": action_data},
                "rag_sources": [],
            }

        return {"result": {"error": f"Tool '{name}' không tồn tại."}, "action": None, "rag_sources": []}

    except Exception as exc:
        return {"result": {"error": str(exc), "hint": "Kiểm tra lại tham số đầu vào hoặc thử công cụ thay thế."}, "action": None, "rag_sources": []}
