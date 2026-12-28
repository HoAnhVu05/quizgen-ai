# -*- coding: utf-8 -*-
"""AI, RAG, payments, support & community collectors for admin dashboard analytics."""

from __future__ import annotations

import os
from typing import Any, Dict, List

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..models import AdminAuditLogDB
from ..shared import (
    get_ai_connection,
    get_payment_connection,
    get_rag_connection,
    get_support_connection,
)
from shared.db_compat import is_postgres_active, read_social_store


def collect_ops_and_community(
    *,
    db: Session,
    time_range: str,
    department: str,
    buckets: Dict[str, Dict[str, Any]],
    doc_state: Dict[str, Any],
    match_user: Any,
    parse_dt: Any,
    record_heat: Any,
    bump_bucket: Any,
    bucket_key: Any,
    in_range: Any,
    add_user_stat: Any,
) -> Dict[str, Any]:
    _match_user = match_user
    _parse_dt = parse_dt
    _record_heat = record_heat
    _bump_bucket = bump_bucket
    _bucket_key = bucket_key
    _in_range = in_range
    _add_user_stat = add_user_stat
    doc_ai_jobs_map = doc_state["doc_ai_jobs_map"]
    doc_ids_in_scope = doc_state["doc_ids_in_scope"]
    doc_retrievals_map = doc_state["doc_retrievals_map"]
    # 4. AI Jobs, Copilot Messages & Tokens
    total_ai_jobs, total_tokens, total_copilot_msgs = 0, 0, 0
    ai_conn = get_ai_connection()
    if ai_conn:
        with ai_conn:
            for jr in ai_conn.execute("SELECT document_id, user_id, prompt_tokens, completion_tokens, created_at FROM generation_jobs").fetchall():
                if not _match_user(jr["user_id"]):
                    continue
                toks = int(jr["prompt_tokens"] or 0) + int(jr["completion_tokens"] or 0)
                dt = _parse_dt(jr["created_at"])
                _record_heat(dt)
                _bump_bucket(dt, "aiJobs", 1)
                bk = _bucket_key(dt)
                if bk in buckets:
                    buckets[bk]["aiTokens"] += toks
                if not _in_range(dt):
                    continue
                total_ai_jobs += 1
                j_did = str(jr["document_id"] or "").strip()
                if j_did:
                    doc_ai_jobs_map[j_did] = doc_ai_jobs_map.get(j_did, 0) + 1
                total_tokens += toks
                _add_user_stat(jr["user_id"], "aiJobs", 1)
                _add_user_stat(jr["user_id"], "aiTokens", toks)
            has_log_tbl = (
                ai_conn.execute(
                    "SELECT 1 FROM information_schema.tables WHERE table_name = 'ai_token_usage_logs'"
                ).fetchone()
                if is_postgres_active()
                else ai_conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_token_usage_logs'"
                ).fetchone()
            )
            if has_log_tbl:
                for tl in ai_conn.execute("SELECT user_id, total_tokens, created_at FROM ai_token_usage_logs").fetchall():
                    if not _match_user(tl["user_id"]):
                        continue
                    dt = _parse_dt(tl["created_at"])
                    toks = int(tl["total_tokens"] or 0)
                    bk = _bucket_key(dt)
                    if bk in buckets:
                        buckets[bk]["aiTokens"] += toks
                    if _in_range(dt):
                        total_tokens += toks
                        _add_user_stat(tl["user_id"], "aiTokens", toks)
            for cm in ai_conn.execute("SELECT user_id, created_at FROM copilot_messages").fetchall():
                if _match_user(cm["user_id"]):
                    dt = _parse_dt(cm["created_at"])
                    _record_heat(dt)
                    _bump_bucket(dt)
                    if _in_range(dt):
                        total_copilot_msgs += 1

    # 5. RAG Vectors, Tokens & Latency
    total_vectors, avg_rag_latency_ms, rag_tokens_used = 0, 0, 0
    r_conn = get_rag_connection()
    if r_conn:
        with r_conn:
            for vi in r_conn.execute("SELECT document_id, user_id, total_vectors, indexed_at FROM vector_indexes").fetchall():
                if not (_match_user(vi["user_id"]) or vi["document_id"] in doc_ids_in_scope):
                    continue
                dt = _parse_dt(vi["indexed_at"])
                if time_range == "all" or _in_range(dt) or vi["document_id"] in doc_ids_in_scope:
                    total_vectors += int(vi["total_vectors"] or 0)
            for uq in r_conn.execute("SELECT user_id, used_tokens FROM usage_quotas").fetchall():
                if _match_user(uq["user_id"]):
                    rag_tokens_used += int(uq["used_tokens"] or 0)
            lat_vals: List[float] = []
            for rt in r_conn.execute("SELECT document_id, user_id, latency_ms, created_at FROM retrieval_logs").fetchall():
                if not _match_user(rt["user_id"]):
                    continue
                dt = _parse_dt(rt["created_at"])
                _record_heat(dt)
                if _in_range(dt):
                    r_did = str(rt["document_id"] or "").strip()
                    if r_did:
                        doc_retrievals_map[r_did] = doc_retrievals_map.get(r_did, 0) + 1
                    if rt["latency_ms"] is not None:
                        lat_vals.append(float(rt["latency_ms"]))
            avg_rag_latency_ms = round(sum(lat_vals) / len(lat_vals), 1) if lat_vals else 0

    # 6. Payments Revenue & Orders
    total_revenue, completed_orders, pending_orders = 0, 0, 0
    p_conn = get_payment_connection()
    if p_conn:
        with p_conn:
            for pr in p_conn.execute("SELECT user_id, user_email, amount_vnd, status, bank_reference, paid_at, created_at FROM orders").fetchall():
                if not (_match_user(pr["user_email"]) or _match_user(pr["user_id"])):
                    continue
                dt = _parse_dt(pr["paid_at"] or pr["created_at"])
                _record_heat(dt)
                if pr["status"] == "COMPLETED":
                    is_admin_manual = str(pr["bank_reference"] or "").upper().startswith("ADMIN_")
                    amt = 0 if is_admin_manual else int(pr["amount_vnd"] or 0)
                    if amt > 0:
                        _bump_bucket(dt, "revenueVnd", amt)
                    if _in_range(dt):
                        total_revenue += amt
                        completed_orders += 1
                elif pr["status"] == "PENDING" and _in_range(dt):
                    pending_orders += 1

    # 7. Support Tickets & CSAT + Community (Forum/Q-Group)
    open_tickets, total_tickets, avg_csat, feedback_cnt = 0, 0, 0.0, 0
    s_conn = get_support_connection()
    if s_conn:
        with s_conn:
            ticket_ids_in_scope = set()
            for tr in s_conn.execute("SELECT id, user_id, user_email, status, created_at FROM support_tickets").fetchall():
                if not (_match_user(tr["user_id"]) or _match_user(tr["user_email"])):
                    continue
                dt = _parse_dt(tr["created_at"])
                _record_heat(dt)
                _bump_bucket(dt)
                if not _in_range(dt):
                    continue
                ticket_ids_in_scope.add(tr["id"])
                total_tickets += 1
                if tr["status"] in ("OPEN", "IN_PROGRESS"):
                    open_tickets += 1
            stars_vals: List[int] = []
            for fb in s_conn.execute("SELECT ticket_id, user_id, rating_stars, created_at FROM support_feedbacks").fetchall():
                if not (_match_user(fb["user_id"]) or fb["ticket_id"] in ticket_ids_in_scope):
                    continue
                dt = _parse_dt(fb["created_at"])
                if _in_range(dt) and fb["rating_stars"] is not None:
                    stars_vals.append(int(fb["rating_stars"]))
            feedback_cnt = len(stars_vals)
            avg_csat = round(sum(stars_vals) / feedback_cnt, 2) if feedback_cnt > 0 else 0.0

    forum_posts_cnt, qgroups_cnt, qgroup_msgs_cnt = 0, 0, 0
    base_doc_data = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "document-service", "data"))
    try:
        arr = read_social_store(os.path.join(base_doc_data, "forum_posts.json"))
        forum_posts_cnt = len(arr) if isinstance(arr, list) else 0
    except Exception:
        pass
    try:
        arr = read_social_store(os.path.join(base_doc_data, "qgroups.json"))
        if isinstance(arr, list):
            qgroups_cnt = len(arr)
            qgroup_msgs_cnt = sum(len(g.get("messages") or []) for g in arr)
    except Exception:
        pass

    all_audit_logs = db.execute(select(AdminAuditLogDB).order_by(desc(AdminAuditLogDB.timestamp))).scalars().all()
    for lg in all_audit_logs:
        if department == "all" or _match_user(lg.actor_email):
            _record_heat(lg.timestamp)
            _bump_bucket(lg.timestamp)
    recent_logs = all_audit_logs[:15]


    return {
        "total_ai_jobs": total_ai_jobs,
        "total_tokens": total_tokens,
        "total_copilot_msgs": total_copilot_msgs,
        "total_vectors": total_vectors,
        "avg_rag_latency_ms": avg_rag_latency_ms,
        "rag_tokens_used": rag_tokens_used,
        "total_revenue": total_revenue,
        "completed_orders": completed_orders,
        "pending_orders": pending_orders,
        "open_tickets": open_tickets,
        "total_tickets": total_tickets,
        "avg_csat": avg_csat,
        "feedback_cnt": feedback_cnt,
        "forum_posts_cnt": forum_posts_cnt,
        "qgroups_cnt": qgroups_cnt,
        "qgroup_msgs_cnt": qgroup_msgs_cnt,
        "recent_logs": recent_logs,
    }
