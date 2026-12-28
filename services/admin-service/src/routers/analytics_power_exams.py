# -*- coding: utf-8 -*-
"""Document, question, exam & variant collectors for admin dashboard analytics."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from shared.db_compat import is_postgres_active
from ..shared import get_doc_connection, get_exam_connection


def collect_docs_and_exams(
    *,
    users_by_id: Dict[str, Dict[str, Any]],
    dept_counts: Dict[str, Dict[str, Any]],
    match_user: Any,
    parse_dt: Any,
    record_heat: Any,
    bump_bucket: Any,
    in_range: Any,
    add_user_stat: Any,
) -> Dict[str, Any]:
    _match_user = match_user
    _parse_dt = parse_dt
    _record_heat = record_heat
    _bump_bucket = bump_bucket
    _in_range = in_range
    _add_user_stat = add_user_stat
    # 2. Documents, Chunks & Top Textbooks
    total_docs, total_pages, total_chunks = 0, 0, 0
    top_textbooks: List[Dict[str, Any]] = []
    doc_questions_map: Dict[str, int] = {}
    doc_ai_jobs_map: Dict[str, int] = {}
    doc_retrievals_map: Dict[str, int] = {}
    doc_conf_sum: Dict[str, int] = {}
    doc_conf_cnt: Dict[str, int] = {}
    doc_ids_in_scope = set()
    d_conn = get_doc_connection()
    if d_conn:
        with d_conn:
            for dr in d_conn.execute("SELECT id, user_id, name, total_pages, chapters_count, status, usage_count, created_at FROM documents").fetchall():
                if not _match_user(dr["user_id"]):
                    continue
                dt = _parse_dt(dr["created_at"])
                _record_heat(dt)
                _bump_bucket(dt, "documents", 1)
                if not _in_range(dt):
                    continue
                doc_ids_in_scope.add(dr["id"])
                total_docs += 1
                pages = int(dr["total_pages"] or 0)
                total_pages += pages
                _add_user_stat(dr["user_id"], "documents", 1)
                u_obj = users_by_id.get(dr["user_id"]) or users_by_id.get(str(dr["user_id"]).lower())
                if u_obj:
                    dept_k = (u_obj.get("department") or "Chưa phân khoa").strip() or "Chưa phân khoa"
                    if dept_k in dept_counts:
                        dept_counts[dept_k]["documents"] += 1
                top_textbooks.append({
                    "id": dr["id"],
                    "name": dr["name"],
                    "pages": pages,
                    "chapters": int(dr["chapters_count"] or 0),
                    "usage": int(dr["usage_count"] or 0),
                    "status": dr["status"],
                })
            for cr in d_conn.execute("SELECT document_id, COUNT(*) AS cnt FROM document_chunks GROUP BY document_id").fetchall():
                if cr["document_id"] in doc_ids_in_scope:
                    total_chunks += int(cr["cnt"] or 0)

    # 3. Questions, Exams, Variants & System Activities
    total_questions, total_exams, total_variants = 0, 0, 0
    bloom_map = {"Nhận biết": 0, "Thông hiểu": 0, "Vận dụng": 0, "Phân tích": 0}
    qtype_code_to_label = {
        "SINGLE_CHOICE": "Trắc nghiệm đơn",
        "TRUE_FALSE_GROUP": "Đúng / Sai",
        "GROUP_PASSAGE": "Bài đọc / Chùm",
        "SHORT_ANSWER": "Trả lời ngắn",
        "MULTIPLE_RESPONSE": "Nhiều ý đúng",
        "MATCHING": "Ghép đôi",
        "ESSAY": "Tự luận",
    }
    qtype_map = {lbl: 0 for lbl in qtype_code_to_label.values()}
    snapshot_qtype_by_qid: Dict[str, str] = {}
    exam_ids_in_scope = set()
    e_conn = get_exam_connection()
    if e_conn:
        with e_conn:
            def _classify_snapshot_question(q_item: Dict[str, Any]) -> str:
                raw_code = str(q_item.get("questionType") or q_item.get("question_type") or "").strip().upper()
                if raw_code in qtype_code_to_label:
                    return qtype_code_to_label[raw_code]
                if q_item.get("statements"):
                    return "Đúng / Sai"
                if q_item.get("passageId") or q_item.get("passage_id") or q_item.get("passageData") or q_item.get("passage_data"):
                    return "Bài đọc / Chùm"
                if q_item.get("matchingPairs") or q_item.get("matching_pairs"):
                    return "Ghép đôi"
                if q_item.get("essayRubric") or q_item.get("essay_rubric") or q_item.get("sampleAnswer") or q_item.get("sample_answer"):
                    return "Tự luận"
                if q_item.get("shortAnswer") is not None or q_item.get("short_answer") is not None:
                    return "Trả lời ngắn"
                c_ids = q_item.get("correctAnswerIds") or q_item.get("correct_answer_ids")
                if isinstance(c_ids, list) and len(c_ids) > 1:
                    return "Nhiều ý đúng"
                return "Trắc nghiệm đơn"

            has_snapshot_col = (
                e_conn.execute(
                    "SELECT 1 FROM information_schema.columns WHERE table_name = 'exams' AND column_name = 'questions_snapshot'"
                ).fetchone()
                if is_postgres_active()
                else any(
                    r["name"] == "questions_snapshot"
                    for r in e_conn.execute("PRAGMA table_info(exams)").fetchall()
                )
            )
            exam_sql = (
                "SELECT id, user_id, created_at, questions_snapshot FROM exams"
                if has_snapshot_col
                else "SELECT id, user_id, created_at FROM exams"
            )
            for er in e_conn.execute(exam_sql).fetchall():
                er_d = dict(er)
                if has_snapshot_col and er_d.get("questions_snapshot"):
                    snap_raw = er_d.get("questions_snapshot")
                    if isinstance(snap_raw, str):
                        try:
                            snap_raw = json.loads(snap_raw)
                        except Exception:
                            snap_raw = []
                    if isinstance(snap_raw, list):
                        for sq in snap_raw:
                            if isinstance(sq, dict) and sq.get("id"):
                                snapshot_qtype_by_qid[str(sq["id"])[:50]] = _classify_snapshot_question(sq)
                if not _match_user(er_d.get("user_id")):
                    continue
                dt = _parse_dt(er_d.get("created_at"))
                _record_heat(dt)
                _bump_bucket(dt, "exams", 1)
                if not _in_range(dt):
                    continue
                exam_ids_in_scope.add(er_d["id"])
                total_exams += 1
                _add_user_stat(er_d.get("user_id"), "exams", 1)
                u_obj = users_by_id.get(er_d.get("user_id")) or users_by_id.get(str(er_d.get("user_id") or "").lower())
                if u_obj:
                    dept_k = (u_obj.get("department") or "Chưa phân khoa").strip() or "Chưa phân khoa"
                    if dept_k in dept_counts:
                        dept_counts[dept_k]["exams"] += 1

            for qr in e_conn.execute("SELECT id, document_id, confidence_score, bloom_level, options, correct_answer_id, question_text, created_by, created_at FROM questions").fetchall():
                if not _match_user(qr["created_by"]):
                    continue
                dt = _parse_dt(qr["created_at"])
                _record_heat(dt)
                _bump_bucket(dt, "questions", 1)
                if not _in_range(dt):
                    continue
                total_questions += 1
                q_did = str(qr["document_id"] or "").strip()
                if q_did:
                    doc_questions_map[q_did] = doc_questions_map.get(q_did, 0) + 1
                    if qr["confidence_score"] is not None:
                        doc_conf_sum[q_did] = doc_conf_sum.get(q_did, 0) + int(qr["confidence_score"])
                        doc_conf_cnt[q_did] = doc_conf_cnt.get(q_did, 0) + 1
                _add_user_stat(qr["created_by"], "questions", 1)
                q_obj = users_by_id.get(qr["created_by"]) or users_by_id.get(str(qr["created_by"] or "").lower())
                if q_obj:
                    q_dept = (q_obj.get("department") or "Chưa phân khoa").strip() or "Chưa phân khoa"
                    if q_dept in dept_counts:
                        dept_counts[q_dept]["questions"] += 1
                bl = str(qr["bloom_level"] or "")
                if "nhận" in bl.lower() or "rem" in bl.lower():
                    bloom_map["Nhận biết"] += 1
                elif "hiểu" in bl.lower() or "und" in bl.lower():
                    bloom_map["Thông hiểu"] += 1
                elif "dụng" in bl.lower() or "app" in bl.lower():
                    bloom_map["Vận dụng"] += 1
                else:
                    bloom_map["Phân tích"] += 1

                qid_key = str(qr["id"] or "")[:50]
                if qid_key in snapshot_qtype_by_qid:
                    qtype_lbl = snapshot_qtype_by_qid[qid_key]
                else:
                    opts_raw = qr["options"]
                    if isinstance(opts_raw, str):
                        try:
                            opts_parsed = json.loads(opts_raw)
                        except Exception:
                            opts_parsed = []
                    elif isinstance(opts_raw, list):
                        opts_parsed = opts_raw
                    else:
                        opts_parsed = []
                    qtxt_l = str(qr["question_text"] or "").lower()
                    corr_raw = str(qr["correct_answer_id"] or "")
                    if len(opts_parsed) == 0:
                        if any(kw in qtxt_l for kw in ("tự luận", "trình bày", "phân tích", "chứng minh", "viết đoạn", "rubric", "essay")):
                            qtype_lbl = "Tự luận"
                        else:
                            qtype_lbl = "Trả lời ngắn"
                    elif len(opts_parsed) == 2:
                        opt_texts = " ".join(str(o.get("text") or "").lower() for o in opts_parsed if isinstance(o, dict))
                        if "đúng" in opt_texts and "sai" in opt_texts:
                            qtype_lbl = "Đúng / Sai"
                        else:
                            qtype_lbl = "Trắc nghiệm đơn"
                    elif "," in corr_raw or "|" in corr_raw:
                        qtype_lbl = "Nhiều ý đúng"
                    elif "nối cột" in qtxt_l or "ghép đôi" in qtxt_l:
                        qtype_lbl = "Ghép đôi"
                    elif "đọc đoạn" in qtxt_l or "đục lỗ" in qtxt_l or "cloze" in qtxt_l:
                        qtype_lbl = "Bài đọc / Chùm"
                    else:
                        qtype_lbl = "Trắc nghiệm đơn"
                qtype_map[qtype_lbl] = qtype_map.get(qtype_lbl, 0) + 1

            for act in e_conn.execute("SELECT user_id, created_at FROM system_activities").fetchall():
                if _match_user(act["user_id"]):
                    dt = _parse_dt(act["created_at"])
                    _record_heat(dt)
                    _bump_bucket(dt)

            for ev in e_conn.execute("SELECT exam_id FROM exam_variants").fetchall():
                if ev["exam_id"] in exam_ids_in_scope:
                    total_variants += 1

    return {
        "total_docs": total_docs,
        "total_pages": total_pages,
        "total_chunks": total_chunks,
        "top_textbooks": top_textbooks,
        "doc_questions_map": doc_questions_map,
        "doc_ai_jobs_map": doc_ai_jobs_map,
        "doc_retrievals_map": doc_retrievals_map,
        "doc_conf_sum": doc_conf_sum,
        "doc_conf_cnt": doc_conf_cnt,
        "doc_ids_in_scope": doc_ids_in_scope,
        "total_questions": total_questions,
        "total_exams": total_exams,
        "total_variants": total_variants,
        "bloom_map": bloom_map,
        "qtype_map": qtype_map,
    }
