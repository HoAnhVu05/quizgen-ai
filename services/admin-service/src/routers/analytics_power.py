import json
import os
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select, desc

from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB
from shared.db_compat import read_social_store, is_postgres_active
from ..shared import (
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_payment_connection,
    get_ai_connection,
    get_rag_connection,
    get_support_connection,
)

router = APIRouter()


def _to_naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _parse_dt(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return _to_naive_utc(val)
    s = str(val).strip()
    if not s:
        return None
    try:
        return _to_naive_utc(datetime.fromisoformat(s.replace("Z", "+00:00")))
    except Exception:
        pass
    s_clean = s.replace("Z", "").split("+")[0].split(".")[0]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s_clean, fmt)
        except Exception:
            pass
    return None


@router.get("/analytics/dashboard-charts")
def get_dashboard_charts(
    time_range: str = Query("30d", alias="range", description="7d | 30d | 12m | all"),
    department: str = Query("all"),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    days_back = 7 if time_range == "7d" else (30 if time_range == "30d" else 365)
    cutoff = datetime(2020, 1, 1) if time_range == "all" else (now - timedelta(days=days_back))

    def _in_range(dt: Optional[datetime]) -> bool:
        if time_range == "all":
            return True
        return dt is not None and dt >= cutoff

    # 1. Load users, aliases, departments, and plan breakdown
    users_by_id: Dict[str, Dict[str, Any]] = {}
    departments_set = set()
    dept_counts: Dict[str, Dict[str, Any]] = {}
    plan_counts: Dict[str, int] = {}
    allowed_user_keys = set()

    with get_auth_connection() as a_conn:
        user_rows = a_conn.execute(
            "SELECT id, email, full_name, department, role, plan_tier, status, is_active, avatar_url FROM users"
        ).fetchall()
        for r in user_rows:
            u = dict(r)
            is_deleted = (u.get("status") or "active") == "deleted"
            dept = (u.get("department") or "Khoa Công nghệ Thông tin").strip()
            if not is_deleted:
                departments_set.add(dept)
                if dept not in dept_counts:
                    dept_counts[dept] = {"department": dept, "users": 0, "documents": 0, "exams": 0}
                dept_counts[dept]["users"] += 1

                tier = (u.get("plan_tier") or "FREE").upper()
                plan_counts[tier] = plan_counts.get(tier, 0) + 1

            users_by_id[u["id"]] = u
            users_by_id[u["email"].lower()] = u
            short_id = u["id"].replace("usr-", "")
            if short_id and short_id not in users_by_id:
                users_by_id[short_id] = u
            if department == "all" or dept.lower() == department.lower():
                allowed_user_keys.update([u["id"], u["email"].lower(), short_id])

        token_rows = a_conn.execute("SELECT user_id, created_at, revoked FROM user_tokens").fetchall()

    def _match_user(uid_or_email: Optional[str]) -> bool:
        if department == "all":
            return True
        if not uid_or_email:
            return False
        s = str(uid_or_email).strip()
        return s in allowed_user_keys or s.lower() in allowed_user_keys

    # Initialize buckets (daily for 7d/30d, monthly for 12m/all)
    is_monthly = time_range in ("12m", "all")
    buckets: Dict[str, Dict[str, Any]] = {}
    ordered_keys: List[str] = []
    if is_monthly:
        for i in range(11, -1, -1):
            m_dt = (now.replace(day=1) - timedelta(days=i * 28)).replace(day=1)
            k = m_dt.strftime("%Y-%m")
            if k not in buckets:
                ordered_keys.append(k)
                buckets[k] = {
                    "date": k, "label": f"T{m_dt.month}/{str(m_dt.year)[2:]}",
                    "totalActions": 0, "aiTokens": 0, "aiJobs": 0, "questions": 0, "exams": 0, "documents": 0, "revenueVnd": 0
                }
    else:
        for i in range(days_back - 1, -1, -1):
            d = now - timedelta(days=i)
            k = d.strftime("%Y-%m-%d")
            ordered_keys.append(k)
            buckets[k] = {
                "date": k, "label": d.strftime("%d/%m"),
                "totalActions": 0, "aiTokens": 0, "aiJobs": 0, "questions": 0, "exams": 0, "documents": 0, "revenueVnd": 0
            }

    def _bucket_key(dt: Optional[datetime]) -> Optional[str]:
        dt_n = _to_naive_utc(dt)
        if not dt_n:
            return None
        return dt_n.strftime("%Y-%m") if is_monthly else dt_n.strftime("%Y-%m-%d")

    def _bump_bucket(dt: Optional[datetime], field: Optional[str] = None, inc: int = 1):
        bk = _bucket_key(dt)
        if bk in buckets:
            buckets[bk]["totalActions"] += 1
            if field:
                buckets[bk][field] += inc

    heatmap = [[0 for _ in range(24)] for _ in range(7)]
    def _record_heat(dt: Optional[datetime], weight: int = 1):
        dt_n = _to_naive_utc(dt)
        if dt_n and dt_n >= cutoff:
            heatmap[dt_n.weekday()][dt_n.hour] += weight

    user_scores: Dict[str, Dict[str, Any]] = {}
    for uid, u in users_by_id.items():
        if uid == u["id"] and _match_user(u["id"]):
            user_scores[u["id"]] = {
                "userId": u["id"],
                "email": u["email"],
                "fullName": u["full_name"] or u["email"],
                "department": u["department"] or "Khác",
                "planTier": (u.get("plan_tier") or "FREE").upper(),
                "avatarUrl": u.get("avatar_url"),
                "documents": 0, "questions": 0, "exams": 0, "aiTokens": 0, "sessions": 0, "score": 0,
            }

    def _add_user_stat(uid_raw: Optional[str], field: str, inc: int = 1):
        if not uid_raw:
            return
        u = users_by_id.get(uid_raw) or users_by_id.get(str(uid_raw).lower())
        if not u:
            # Chỉ thống kê tài khoản thực tế đang tồn tại trong auth.db (Zero Mock)
            return
        key = u["id"]
        if key not in user_scores:
            return
        user_scores[key][field] += inc
        user_scores[key]["score"] += (inc if field != "aiTokens" else max(1, inc // 1000))

    # Login sessions from auth.db
    active_sessions, total_sessions = 0, 0
    for tr in token_rows:
        if not _match_user(tr["user_id"]):
            continue
        dt = _parse_dt(tr["created_at"])
        _record_heat(dt, 1)
        _bump_bucket(dt)
        if not _in_range(dt):
            continue
        total_sessions += 1
        if not tr["revoked"]:
            active_sessions += 1
        _add_user_stat(tr["user_id"], "sessions", 1)

    # 2. Documents, Chunks & Top Textbooks
    total_docs, total_pages, total_chunks = 0, 0, 0
    top_textbooks: List[Dict[str, Any]] = []
    doc_ids_in_scope = set()
    d_conn = get_doc_connection()
    if d_conn:
        with d_conn:
            for dr in d_conn.execute("SELECT id, user_id, name, total_pages, chapters_count, status, usage_count, created_at FROM documents").fetchall():
                if not _match_user(dr["user_id"]):
                    continue
                dt = _parse_dt(dr["created_at"])
                _record_heat(dt, 2)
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
                    dept_k = (u_obj.get("department") or "Chưa phân khoa").strip()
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
            for cr in d_conn.execute("SELECT document_id FROM document_chunks").fetchall():
                if cr["document_id"] in doc_ids_in_scope:
                    total_chunks += 1

    # 3. Questions, Exams, Variants & System Activities
    total_questions, total_exams, total_variants = 0, 0, 0
    bloom_map = {"Nhận biết": 0, "Thông hiểu": 0, "Vận dụng": 0, "Phân tích": 0}
    qtype_map = {"Trắc nghiệm 4 chọn": 0, "Đúng/Sai": 0, "Trả lời ngắn / Tự luận": 0}
    exam_ids_in_scope = set()
    e_conn = get_exam_connection()
    if e_conn:
        with e_conn:
            for qr in e_conn.execute("SELECT bloom_level, options, created_by, created_at FROM questions").fetchall():
                if not _match_user(qr["created_by"]):
                    continue
                dt = _parse_dt(qr["created_at"])
                _record_heat(dt, 1)
                _bump_bucket(dt, "questions", 1)
                if not _in_range(dt):
                    continue
                total_questions += 1
                _add_user_stat(qr["created_by"], "questions", 1)
                bl = str(qr["bloom_level"] or "")
                if "nhận" in bl.lower() or "rem" in bl.lower():
                    bloom_map["Nhận biết"] += 1
                elif "hiểu" in bl.lower() or "und" in bl.lower():
                    bloom_map["Thông hiểu"] += 1
                elif "dụng" in bl.lower() or "app" in bl.lower():
                    bloom_map["Vận dụng"] += 1
                else:
                    bloom_map["Phân tích"] += 1
                opts = str(qr["options"] or "")
                if len(opts) < 10:
                    qtype_map["Trả lời ngắn / Tự luận"] += 1
                elif '"Đúng"' in opts and '"Sai"' in opts and opts.count('"id"') <= 2:
                    qtype_map["Đúng/Sai"] += 1
                else:
                    qtype_map["Trắc nghiệm 4 chọn"] += 1

            for er in e_conn.execute("SELECT id, user_id, created_at FROM exams").fetchall():
                if not _match_user(er["user_id"]):
                    continue
                dt = _parse_dt(er["created_at"])
                _record_heat(dt, 3)
                _bump_bucket(dt, "exams", 1)
                if not _in_range(dt):
                    continue
                exam_ids_in_scope.add(er["id"])
                total_exams += 1
                _add_user_stat(er["user_id"], "exams", 1)
                u_obj = users_by_id.get(er["user_id"]) or users_by_id.get(str(er["user_id"]).lower())
                if u_obj:
                    dept_k = (u_obj.get("department") or "Chưa phân khoa").strip()
                    if dept_k in dept_counts:
                        dept_counts[dept_k]["exams"] += 1

            for act in e_conn.execute("SELECT user_id, created_at FROM system_activities").fetchall():
                if _match_user(act["user_id"]):
                    dt = _parse_dt(act["created_at"])
                    _record_heat(dt, 1)
                    _bump_bucket(dt)

            for ev in e_conn.execute("SELECT exam_id FROM exam_variants").fetchall():
                if ev["exam_id"] in exam_ids_in_scope:
                    total_variants += 1

    # 4. AI Jobs, Copilot Messages & Tokens
    total_ai_jobs, total_tokens, total_copilot_msgs = 0, 0, 0
    ai_conn = get_ai_connection()
    if ai_conn:
        with ai_conn:
            for jr in ai_conn.execute("SELECT user_id, prompt_tokens, completion_tokens, created_at FROM generation_jobs").fetchall():
                if not _match_user(jr["user_id"]):
                    continue
                toks = int(jr["prompt_tokens"] or 0) + int(jr["completion_tokens"] or 0)
                dt = _parse_dt(jr["created_at"])
                _record_heat(dt, 2)
                _bump_bucket(dt, "aiJobs", 1)
                bk = _bucket_key(dt)
                if bk in buckets:
                    buckets[bk]["aiTokens"] += toks
                if not _in_range(dt):
                    continue
                total_ai_jobs += 1
                total_tokens += toks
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
                    _record_heat(dt, 1)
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
            for rt in r_conn.execute("SELECT user_id, latency_ms, created_at FROM retrieval_logs").fetchall():
                if not _match_user(rt["user_id"]):
                    continue
                dt = _parse_dt(rt["created_at"])
                _record_heat(dt, 1)
                if _in_range(dt) and rt["latency_ms"] is not None:
                    lat_vals.append(float(rt["latency_ms"]))
            avg_rag_latency_ms = round(sum(lat_vals) / len(lat_vals), 1) if lat_vals else 0

    # 6. Payments Revenue & Orders
    total_revenue, completed_orders, pending_orders = 0, 0, 0
    p_conn = get_payment_connection()
    if p_conn:
        with p_conn:
            for pr in p_conn.execute("SELECT user_id, user_email, amount_vnd, status, paid_at, created_at FROM orders").fetchall():
                if not (_match_user(pr["user_email"]) or _match_user(pr["user_id"])):
                    continue
                dt = _parse_dt(pr["paid_at"] or pr["created_at"])
                if pr["status"] == "COMPLETED":
                    amt = int(pr["amount_vnd"] or 0)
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

    recent_logs = db.execute(select(AdminAuditLogDB).order_by(desc(AdminAuditLogDB.timestamp)).limit(15)).scalars().all()
    for lg in recent_logs:
        _record_heat(lg.timestamp, 1)
        _bump_bucket(lg.timestamp)

    # Peak hour detection
    day_names = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "CN"]
    peak_val, peak_day, peak_hour = -1, 0, 9
    for d_idx in range(7):
        for h_idx in range(24):
            if heatmap[d_idx][h_idx] > peak_val:
                peak_val = heatmap[d_idx][h_idx]
                peak_day, peak_hour = d_idx, h_idx

    top_users = sorted(user_scores.values(), key=lambda x: x["score"], reverse=True)[:10]
    dept_breakdown = sorted(dept_counts.values(), key=lambda x: (x["users"] * 10 + x["exams"] * 3 + x["documents"]), reverse=True)
    top_textbooks_sorted = sorted(top_textbooks, key=lambda x: (x["pages"] + x["usage"] * 50), reverse=True)[:8]

    return {
        "status": "success",
        "range": time_range,
        "department": department,
        "departmentsList": sorted(list(departments_set)),
        "dailySeries": [buckets[k] for k in ordered_keys],
        "funnel": [
            {"stage": "1. Giáo trình tải lên", "count": total_docs, "unit": "tài liệu"},
            {"stage": "2. Chunks RAG lập chỉ mục", "count": total_chunks, "unit": "chunks"},
            {"stage": "3. Câu hỏi AI đã sinh", "count": total_questions, "unit": "câu hỏi"},
            {"stage": "4. Đề thi đóng gói", "count": total_exams, "unit": "đề thi"},
            {"stage": "5. Mã đề hoán vị xuất", "count": total_variants, "unit": "mã đề"},
        ],
        "heatmap": {
            "days": day_names,
            "matrix": heatmap,
            "peakDay": day_names[peak_day],
            "peakHour": peak_hour,
            "peakActivityCount": max(0, peak_val),
        },
        "topUsers": top_users,
        "topTextbooks": top_textbooks_sorted,
        "departmentBreakdown": dept_breakdown,
        "planBreakdown": plan_counts,
        "bloomCounts": bloom_map,
        "questionTypes": qtype_map,
        "interactionSummary": {
            "totalDocuments": total_docs,
            "totalPages": total_pages,
            "totalChunks": total_chunks,
            "totalVectors": total_vectors,
            "avgRagLatencyMs": avg_rag_latency_ms,
            "totalAiJobs": total_ai_jobs,
            "llmTokens": total_tokens,
            "totalTokens": total_tokens + rag_tokens_used,
            "ragTokensUsed": rag_tokens_used,
            "totalCopilotMsgs": total_copilot_msgs,
            "totalQuestions": total_questions,
            "totalExams": total_exams,
            "totalVariants": total_variants,
            "completedOrders": completed_orders,
            "pendingOrders": pending_orders,
            "totalRevenueVnd": total_revenue,
            "totalTickets": total_tickets,
            "openTickets": open_tickets,
            "avgCsatStars": avg_csat,
            "feedbacksCount": feedback_cnt,
            "activeSessions": active_sessions,
            "totalSessions": total_sessions,
            "forumPostsCount": forum_posts_cnt,
            "qgroupsCount": qgroups_cnt,
            "qgroupMessagesCount": qgroup_msgs_cnt,
        },
        "recentAuditChanges": [
            {
                "id": lg.id,
                "timestamp": lg.timestamp.isoformat() if lg.timestamp else "",
                "actor": lg.actor_email,
                "action": lg.action,
                "detail": lg.detail,
                "severity": lg.severity,
            }
            for lg in recent_logs
        ],
    }


from .admin_ai_analyst import generate_executive_ai_insights, ask_admin_ai_analyst


@router.post("/analytics/ai-insights")
async def generate_ai_admin_insights(payload: Optional[Dict[str, Any]] = None, db: Session = Depends(get_db)):
    """Phân tích sức khỏe, hiệu suất và bất thường toàn hệ thống cho Admin bằng Gemini AI + Multi-DB Telemetry."""
    charts = get_dashboard_charts(
        time_range=(payload or {}).get("range", "7d"),
        department=(payload or {}).get("department", "all"),
        db=db,
    )
    return await generate_executive_ai_insights(charts, db)

@router.post("/analytics/ai-chat")
async def chat_ai_admin_analyst(payload: Dict[str, Any], db: Session = Depends(get_db)):
    """Hỏi-đáp tương tác với Quanta Admin AI Analyst dựa trên số liệu thực tế của toàn hệ thống."""
    question = str((payload or {}).get("question") or "").strip()
    if not question:
        return {"status": "error", "answer": "Vui lòng nhập câu hỏi phân tích."}
    charts = get_dashboard_charts(
        time_range=(payload or {}).get("range", "7d"),
        department=(payload or {}).get("department", "all"),
        db=db,
    )
    history = (payload or {}).get("history") or []
    return await ask_admin_ai_analyst(question, charts, history, db)
