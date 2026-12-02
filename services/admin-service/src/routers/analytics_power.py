import json
import os
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select, desc

from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB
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

DEFAULT_SYSTEM_CONFIG: Dict[str, Any] = {
    "allow_registration": True,
    "default_ai_model": "gemini-2.5-flash",
    "max_upload_mb": 50,
    "peak_exam_mode": False,
    "vat_rate_percent": 8,
    "feature_flags": {
        "forum_enabled": True,
        "qgroup_enabled": True,
        "payments_enabled": True,
        "ai_copilot_enabled": True,
        "qti_export_enabled": True,
    },
}


class SystemConfigUpdateRequest(BaseModel):
    allow_registration: Optional[bool] = None
    default_ai_model: Optional[str] = None
    max_upload_mb: Optional[int] = None
    peak_exam_mode: Optional[bool] = None
    vat_rate_percent: Optional[float] = None
    feature_flags: Optional[Dict[str, bool]] = None
    actor_email: Optional[str] = None


def _parse_dt(val: Any) -> Optional[datetime]:
    if not val:
        return None
    s = str(val).strip()
    if not s:
        return None
    s_clean = s.replace("Z", "").split("+")[0].split(".")[0]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s_clean, fmt)
        except Exception:
            pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _load_system_config(db: Session) -> Dict[str, Any]:
    row = db.execute(select(AdminConfigDB).filter_by(key="system_master_config")).scalar_one_or_none()
    cfg = json.loads(json.dumps(DEFAULT_SYSTEM_CONFIG))
    if row and row.value:
        try:
            saved = json.loads(row.value)
            for k, v in saved.items():
                if k == "feature_flags" and isinstance(v, dict):
                    cfg["feature_flags"].update(v)
                else:
                    cfg[k] = v
        except Exception:
            pass
    return cfg


@router.get("/system-config")
def get_system_config(db: Session = Depends(get_db)):
    return {"status": "success", "config": _load_system_config(db)}


@router.put("/system-config")
def update_system_config(req: SystemConfigUpdateRequest, db: Session = Depends(get_db)):
    cfg = _load_system_config(db)
    changed_keys: List[str] = []
    for field in ("allow_registration", "default_ai_model", "max_upload_mb", "peak_exam_mode", "vat_rate_percent"):
        val = getattr(req, field)
        if val is not None and cfg.get(field) != val:
            cfg[field] = val
            changed_keys.append(f"{field}={val}")
    if req.feature_flags is not None:
        cfg["feature_flags"].update(req.feature_flags)
        changed_keys.append("feature_flags")

    row = db.execute(select(AdminConfigDB).filter_by(key="system_master_config")).scalar_one_or_none()
    if row:
        row.value = json.dumps(cfg, ensure_ascii=False)
        row.updated_at = datetime.utcnow()
    else:
        db.add(AdminConfigDB(
            key="system_master_config",
            value=json.dumps(cfg, ensure_ascii=False),
            description="Cấu hình vận hành toàn hệ thống QuizGen AI",
        ))
    if changed_keys:
        db.add(AdminAuditLogDB(
            actor_email=req.actor_email or "quizgen.ai.team@gmail.com",
            action="ADMIN_UPDATE_SYSTEM_CONFIG",
            detail=f"Cập nhật cấu hình hệ thống: {', '.join(changed_keys)}",
            severity="warning" if "allow_registration" in str(changed_keys) or "feature_flags" in changed_keys else "info",
        ))
    db.commit()
    return {"status": "success", "config": cfg}


@router.get("/analytics/dashboard-charts")
def get_dashboard_charts(
    time_range: str = Query("30d", alias="range", description="7d | 30d | 12m | all"),
    department: str = Query("all"),
    db: Session = Depends(get_db),
):
    now = datetime.utcnow()
    days_back = 7 if time_range == "7d" else (30 if time_range == "30d" else 365)
    cutoff = datetime(2020, 1, 1) if time_range in ("all", "12m") else (now - timedelta(days=days_back))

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
            dept = (u.get("department") or "Khoa Công nghệ Thông tin").strip()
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
        if not dt:
            return None
        return dt.strftime("%Y-%m") if is_monthly else dt.strftime("%Y-%m-%d")

    def _bump_bucket(dt: Optional[datetime], field: Optional[str] = None, inc: int = 1):
        bk = _bucket_key(dt)
        if bk in buckets:
            buckets[bk]["totalActions"] += 1
            if field:
                buckets[bk][field] += inc

    heatmap = [[0 for _ in range(24)] for _ in range(7)]
    def _record_heat(dt: Optional[datetime], weight: int = 1):
        if dt and dt >= cutoff:
            heatmap[dt.weekday()][dt.hour] += weight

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
        key = u["id"] if u else str(uid_raw)
        if key not in user_scores:
            user_scores[key] = {
                "userId": u["id"] if u else key,
                "email": u["email"] if u else key,
                "fullName": u["full_name"] if u else key,
                "department": u["department"] if u else "Khác",
                "planTier": (u.get("plan_tier") or "FREE").upper() if u else "FREE",
                "avatarUrl": u.get("avatar_url") if u else None,
                "documents": 0, "questions": 0, "exams": 0, "aiTokens": 0, "sessions": 0, "score": 0,
            }
        user_scores[key][field] += inc
        user_scores[key]["score"] += (inc if field != "aiTokens" else max(1, inc // 1000))

    # Login sessions from auth.db
    active_sessions, total_sessions = 0, 0
    for tr in token_rows:
        if not _match_user(tr["user_id"]):
            continue
        total_sessions += 1
        if not tr["revoked"]:
            active_sessions += 1
        _add_user_stat(tr["user_id"], "sessions", 1)
        dt = _parse_dt(tr["created_at"])
        _record_heat(dt, 1)
        _bump_bucket(dt)

    # 2. Documents, Chunks & Top Textbooks
    total_docs, total_pages, total_chunks = 0, 0, 0
    top_textbooks: List[Dict[str, Any]] = []
    d_conn = get_doc_connection()
    if d_conn:
        with d_conn:
            for dr in d_conn.execute("SELECT id, user_id, name, total_pages, chapters_count, status, usage_count, created_at FROM documents").fetchall():
                if not _match_user(dr["user_id"]):
                    continue
                dt = _parse_dt(dr["created_at"])
                total_docs += 1
                pages = int(dr["total_pages"] or 0)
                total_pages += pages
                _add_user_stat(dr["user_id"], "documents", 1)
                _record_heat(dt, 2)
                _bump_bucket(dt, "documents", 1)
                u_obj = users_by_id.get(dr["user_id"]) or users_by_id.get(str(dr["user_id"]).lower())
                if u_obj:
                    dept_k = (u_obj.get("department") or "Khoa Công nghệ Thông tin").strip()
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
            rc = d_conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()
            total_chunks = rc[0] if rc else 0

    # 3. Questions, Exams, Variants & System Activities
    total_questions, total_exams, total_variants = 0, 0, 0
    bloom_map = {"Nhận biết": 0, "Thông hiểu": 0, "Vận dụng": 0, "Phân tích": 0}
    qtype_map = {"Trắc nghiệm 4 chọn": 0, "Đúng/Sai": 0, "Trả lời ngắn / Tự luận": 0}
    e_conn = get_exam_connection()
    if e_conn:
        with e_conn:
            for qr in e_conn.execute("SELECT bloom_level, options, created_by, created_at FROM questions").fetchall():
                if not _match_user(qr["created_by"]):
                    continue
                total_questions += 1
                _add_user_stat(qr["created_by"], "questions", 1)
                dt = _parse_dt(qr["created_at"])
                _record_heat(dt, 1)
                _bump_bucket(dt, "questions", 1)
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

            for er in e_conn.execute("SELECT user_id, created_at FROM exams").fetchall():
                if not _match_user(er["user_id"]):
                    continue
                total_exams += 1
                _add_user_stat(er["user_id"], "exams", 1)
                dt = _parse_dt(er["created_at"])
                _record_heat(dt, 3)
                _bump_bucket(dt, "exams", 1)
                u_obj = users_by_id.get(er["user_id"]) or users_by_id.get(str(er["user_id"]).lower())
                if u_obj:
                    dept_k = (u_obj.get("department") or "Khoa Công nghệ Thông tin").strip()
                    if dept_k in dept_counts:
                        dept_counts[dept_k]["exams"] += 1

            for act in e_conn.execute("SELECT user_id, created_at FROM system_activities").fetchall():
                if _match_user(act["user_id"]):
                    dt = _parse_dt(act["created_at"])
                    _record_heat(dt, 1)
                    _bump_bucket(dt)

            rv = e_conn.execute("SELECT COUNT(*) FROM exam_variants").fetchone()
            total_variants = rv[0] if rv else 0

    # 4. AI Jobs, Copilot Messages & Tokens
    total_ai_jobs, total_tokens, total_copilot_msgs = 0, 0, 0
    ai_conn = get_ai_connection()
    if ai_conn:
        with ai_conn:
            for jr in ai_conn.execute("SELECT user_id, prompt_tokens, completion_tokens, created_at FROM generation_jobs").fetchall():
                if not _match_user(jr["user_id"]):
                    continue
                total_ai_jobs += 1
                toks = int(jr["prompt_tokens"] or 0) + int(jr["completion_tokens"] or 0)
                total_tokens += toks
                _add_user_stat(jr["user_id"], "aiTokens", toks)
                dt = _parse_dt(jr["created_at"])
                _record_heat(dt, 2)
                _bump_bucket(dt, "aiJobs", 1)
                bk = _bucket_key(dt)
                if bk in buckets:
                    buckets[bk]["aiTokens"] += toks
            for cm in ai_conn.execute("SELECT user_id, created_at FROM copilot_messages").fetchall():
                if _match_user(cm["user_id"]):
                    total_copilot_msgs += 1
                    dt = _parse_dt(cm["created_at"])
                    _record_heat(dt, 1)
                    _bump_bucket(dt)

    # 5. RAG Vectors & Latency
    total_vectors, avg_rag_latency_ms = 0, 0
    r_conn = get_rag_connection()
    if r_conn:
        with r_conn:
            rv = r_conn.execute("SELECT COALESCE(SUM(total_vectors), 0) FROM vector_indexes").fetchone()
            total_vectors = int(rv[0] or 0) if rv else 0
            rl = r_conn.execute("SELECT AVG(latency_ms) FROM retrieval_logs").fetchone()
            avg_rag_latency_ms = round(float(rl[0] or 0), 1) if rl and rl[0] else 0
            for rt in r_conn.execute("SELECT created_at FROM retrieval_logs").fetchall():
                _record_heat(_parse_dt(rt["created_at"]), 1)

    # 6. Payments Revenue & Orders
    total_revenue, completed_orders, pending_orders = 0, 0, 0
    p_conn = get_payment_connection()
    if p_conn:
        with p_conn:
            for pr in p_conn.execute("SELECT user_email, amount_vnd, status, paid_at, created_at FROM orders").fetchall():
                if not _match_user(pr["user_email"]):
                    continue
                if pr["status"] == "COMPLETED":
                    amt = int(pr["amount_vnd"] or 0)
                    total_revenue += amt
                    completed_orders += 1
                    dt = _parse_dt(pr["paid_at"] or pr["created_at"])
                    _bump_bucket(dt, "revenueVnd", amt)
                elif pr["status"] == "PENDING":
                    pending_orders += 1

    # 7. Support Tickets & CSAT + Community (Forum/Q-Group)
    open_tickets, total_tickets, avg_csat = 0, 0, 5.0
    s_conn = get_support_connection()
    if s_conn:
        with s_conn:
            r_all = s_conn.execute("SELECT COUNT(*) FROM support_tickets").fetchone()
            r_open = s_conn.execute("SELECT COUNT(*) FROM support_tickets WHERE status IN ('OPEN','IN_PROGRESS')").fetchone()
            r_csat = s_conn.execute("SELECT AVG(rating_stars) FROM support_feedbacks").fetchone()
            total_tickets = r_all[0] if r_all else 0
            open_tickets = r_open[0] if r_open else 0
            avg_csat = round(float(r_csat[0]), 2) if r_csat and r_csat[0] else 5.0

    forum_posts_cnt, qgroups_cnt, qgroup_msgs_cnt = 0, 0, 0
    base_doc_data = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "document-service", "data"))
    try:
        fp = os.path.join(base_doc_data, "forum_posts.json")
        if os.path.exists(fp):
            with open(fp, "r", encoding="utf-8") as f:
                arr = json.load(f)
                forum_posts_cnt = len(arr) if isinstance(arr, list) else 0
    except Exception:
        pass
    try:
        qg = os.path.join(base_doc_data, "qgroups.json")
        if os.path.exists(qg):
            with open(qg, "r", encoding="utf-8") as f:
                arr = json.load(f)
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
            "totalTokens": total_tokens,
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


@router.post("/analytics/ai-insights")
def generate_ai_admin_insights(payload: Optional[Dict[str, Any]] = None, db: Session = Depends(get_db)):
    """Phân tích sức khỏe, hiệu suất và bất thường toàn hệ thống cho Admin (Quanta AI Analyst)."""
    charts = get_dashboard_charts(time_range=(payload or {}).get("range", "7d"), department=(payload or {}).get("department", "all"), db=db)
    summary = charts["interactionSummary"]

    total_users, locked_users, free_users = 0, 0, 0
    with get_auth_connection() as a_conn:
        for r in a_conn.execute("SELECT status, is_active, plan_tier FROM users").fetchall():
            total_users += 1
            if r["status"] == "locked" or not r["is_active"]:
                locked_users += 1
            if (r["plan_tier"] or "FREE").upper() == "FREE":
                free_users += 1

    insights: List[Dict[str, Any]] = []

    if summary["totalDocuments"] > 0 and summary["totalQuestions"] == 0:
        insights.append({
            "severity": "warning",
            "title": "Giáo trình đã tải nhưng chưa sinh câu hỏi",
            "detail": f"Hiện có {summary['totalDocuments']} giáo trình ({summary['totalChunks']} chunks) nhưng tỷ lệ chuyển đổi sang câu hỏi cần đẩy mạnh.",
            "recommendedAction": "Kiểm tra tab Đề thi & Giáo trình hoặc gửi hướng dẫn tạo đề tới giảng viên.",
            "targetTab": "exams",
        })
    elif summary["totalQuestions"] > 0:
        q_per_doc = round(summary["totalQuestions"] / max(1, summary["totalDocuments"]), 1)
        insights.append({
            "severity": "success",
            "title": "Hiệu suất chuyển đổi Giáo trình → Câu hỏi ổn định",
            "detail": f"Trung bình {q_per_doc} câu hỏi/giáo trình; tổng {summary['totalExams']} đề thi và {summary['totalVariants']} mã đề hoán vị đã tạo.",
            "recommendedAction": "Tiếp tục duy trì ma trận chuẩn Bloom 40-30-20-10.",
            "targetTab": "exams",
        })

    if summary["openTickets"] > 0:
        insights.append({
            "severity": "critical",
            "title": f"Có {summary['openTickets']} Ticket hỗ trợ đang chờ xử lý",
            "detail": "Một số giảng viên đang chờ phản hồi kỹ thuật hoặc hỗ trợ thanh toán.",
            "recommendedAction": "Mở trung tâm Hỗ trợ kỹ thuật để xử lý ngay.",
            "targetTab": "support",
        })

    if total_users > 0 and (free_users / total_users) >= 0.6:
        insights.append({
            "severity": "info",
            "title": f"{free_users}/{total_users} tài khoản đang ở gói FREE",
            "detail": f"Tỷ lệ gói miễn phí chiếm {round(free_users * 100 / total_users)}%. Có thể tạo mã giảm giá ưu đãi nâng cấp PRO.",
            "recommendedAction": "Chuyển sang Gói cước & Doanh thu để phát hành Voucher học thuật.",
            "targetTab": "payments",
        })

    peak = charts["heatmap"]
    insights.append({
        "severity": "info",
        "title": f"Khung giờ cao điểm: {peak['peakDay']} lúc {peak['peakHour']:02d}:00",
        "detail": f"Ghi nhận {peak['peakActivityCount']} tác vụ tập trung tại khung giờ này. Khuyến nghị bật chế độ Giờ cao điểm Khảo thí nếu sắp thi cuối kỳ.",
        "recommendedAction": "Kiểm tra Cài đặt vận hành hoặc Lịch sử Pipeline.",
        "targetTab": "overview",
    })

    return {
        "status": "success",
        "generatedAt": datetime.utcnow().isoformat(),
        "headline": f"Quanta AI đã rà soát {total_users} tài khoản, {summary['totalDocuments']} giáo trình, {summary['totalExams']} đề thi và {summary['totalTokens']:,} tokens AI.",
        "insights": insights,
        "metricsSnapshot": summary,
    }
