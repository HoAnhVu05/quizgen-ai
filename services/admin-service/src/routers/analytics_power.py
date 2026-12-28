import calendar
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
from .token_management import _load_active_subscriptions_map, _normalize_tier
from ..shared import (
    get_from_analytics_cache,
    set_to_analytics_cache,
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_payment_connection,
    get_ai_connection,
    get_rag_connection,
    get_support_connection,
)

router = APIRouter()
VN_OFFSET = timedelta(hours=7)


from .analytics_power_assemble import assemble_dashboard_charts_response
from .analytics_power_exams import collect_docs_and_exams
from .analytics_power_ops import collect_ops_and_community


def _to_naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _to_vn_naive(dt: Optional[datetime]) -> Optional[datetime]:
    utc_dt = _to_naive_utc(dt)
    return (utc_dt + VN_OFFSET) if utc_dt is not None else None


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
    heat_year: Optional[int] = Query(None, ge=2020, le=2100),
    heat_month: Optional[int] = Query(None, ge=1, le=12),
    db: Session = Depends(get_db),
):
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    now = now_utc + VN_OFFSET
    days_back = 7 if time_range == "7d" else (30 if time_range == "30d" else 365)
    cutoff = datetime(2020, 1, 1) if time_range == "all" else (now - timedelta(days=days_back))
    target_year = heat_year if isinstance(heat_year, int) else now.year
    target_month = heat_month if isinstance(heat_month, int) else now.month
    cache_key = f"dashboard_charts:{time_range}:{department}:{target_year}:{target_month}"
    cached_resp = get_from_analytics_cache(cache_key)
    if cached_resp is not None:
        return cached_resp

    def _in_range(dt: Optional[datetime]) -> bool:
        if time_range == "all":
            return True
        dt_vn = _to_vn_naive(dt)
        return dt_vn is not None and dt_vn >= cutoff

    # 1. Load users, aliases, departments, and true active plan subscriptions
    users_by_id: Dict[str, Dict[str, Any]] = {}
    departments_set = set()
    dept_counts: Dict[str, Dict[str, Any]] = {}
    plan_counts: Dict[str, int] = {}
    plan_dept_counts: Dict[str, Dict[str, int]] = {}
    allowed_user_keys = set()
    active_subs_map = _load_active_subscriptions_map()

    with get_auth_connection() as a_conn:
        user_rows = a_conn.execute(
            "SELECT id, email, full_name, department, role, plan_tier, status, is_active, avatar_url FROM users"
        ).fetchall()
        for r in user_rows:
            u = dict(r)
            is_deleted = (u.get("status") or "active") == "deleted"
            dept = (u.get("department") or "Chưa phân khoa").strip() or "Chưa phân khoa"
            sub = active_subs_map.get(u["id"])
            tier = sub["planCode"] if sub else _normalize_tier(u.get("plan_tier"))
            u["resolvedPlanTier"] = tier

            if not is_deleted:
                departments_set.add(dept)
                if department == "all" or dept.lower() == department.lower():
                    if dept not in dept_counts:
                        dept_counts[dept] = {
                            "department": dept,
                            "users": 0,
                            "documents": 0,
                            "questions": 0,
                            "exams": 0,
                            "plans": {},
                        }
                    dept_counts[dept]["users"] += 1
                    dept_counts[dept]["plans"][tier] = dept_counts[dept]["plans"].get(tier, 0) + 1

                    plan_counts[tier] = plan_counts.get(tier, 0) + 1
                    if tier not in plan_dept_counts:
                        plan_dept_counts[tier] = {}
                    plan_dept_counts[tier][dept] = plan_dept_counts[tier].get(dept, 0) + 1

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

    # Initialize buckets (daily for 7d/30d, monthly for 12m/all in UTC+7)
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
        dt_vn = _to_vn_naive(dt)
        if not dt_vn:
            return None
        return dt_vn.strftime("%Y-%m") if is_monthly else dt_vn.strftime("%Y-%m-%d")

    def _bump_bucket(dt: Optional[datetime], field: Optional[str] = None, inc: int = 1):
        bk = _bucket_key(dt)
        if bk in buckets:
            buckets[bk]["totalActions"] += 1
            if field:
                buckets[bk][field] += inc

    heatmap = [[0 for _ in range(24)] for _ in range(7)]
    days_in_target_month = calendar.monthrange(target_year, target_month)[1]
    monthly_days = [0 for _ in range(days_in_target_month)]
    yearly_months_days = [
        [0 for _ in range(calendar.monthrange(target_year, m)[1])]
        for m in range(1, 13)
    ]
    available_years = {now.year, target_year}
    current_week_start = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    current_week_end = current_week_start + timedelta(days=7)

    def _record_heat(dt: Optional[datetime]):
        dt_vn = _to_vn_naive(dt)
        if not dt_vn:
            return
        available_years.add(dt_vn.year)
        if current_week_start <= dt_vn < current_week_end:
            heatmap[dt_vn.weekday()][dt_vn.hour] += 1
        if dt_vn.year == target_year:
            yearly_months_days[dt_vn.month - 1][dt_vn.day - 1] += 1
            if dt_vn.month == target_month:
                monthly_days[dt_vn.day - 1] += 1

    user_scores: Dict[str, Dict[str, Any]] = {}
    for uid, u in users_by_id.items():
        role_l = (u.get("role") or "lecturer").lower()
        is_deleted = (u.get("status") or "active") == "deleted"
        if uid == u["id"] and not is_deleted and role_l not in ("admin", "superadmin") and _match_user(u["id"]):
            user_scores[u["id"]] = {
                "userId": u["id"],
                "email": u["email"],
                "fullName": u["full_name"] or u["email"],
                "department": u["department"] or "Khác",
                "role": role_l,
                "planTier": u.get("resolvedPlanTier") or _normalize_tier(u.get("plan_tier")),
                "avatarUrl": u.get("avatar_url"),
                "documents": 0,
                "questions": 0,
                "exams": 0,
                "aiJobs": 0,
                "aiTokens": 0,
                "sessions": 0,
                "score": 0,
            }

    _score_weights = {
        "documents": 5,
        "exams": 4,
        "questions": 1,
        "sessions": 1,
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
        weight = _score_weights.get(field, 0)
        if weight:
            user_scores[key]["score"] += inc * weight

    # Login sessions from auth.db
    active_sessions, total_sessions = 0, 0
    for tr in token_rows:
        if not _match_user(tr["user_id"]):
            continue
        dt = _parse_dt(tr["created_at"])
        _record_heat(dt)
        _bump_bucket(dt)
        if not _in_range(dt):
            continue
        total_sessions += 1
        if not tr["revoked"]:
            active_sessions += 1
        _add_user_stat(tr["user_id"], "sessions", 1)


    doc_state = collect_docs_and_exams(
        users_by_id=users_by_id,
        dept_counts=dept_counts,
        match_user=_match_user,
        parse_dt=_parse_dt,
        record_heat=_record_heat,
        bump_bucket=_bump_bucket,
        in_range=_in_range,
        add_user_stat=_add_user_stat,
    )
    ops_state = collect_ops_and_community(
        db=db,
        time_range=time_range,
        department=department,
        buckets=buckets,
        doc_state=doc_state,
        match_user=_match_user,
        parse_dt=_parse_dt,
        record_heat=_record_heat,
        bump_bucket=_bump_bucket,
        bucket_key=_bucket_key,
        in_range=_in_range,
        add_user_stat=_add_user_stat,
    )
    result = assemble_dashboard_charts_response({
        "time_range": time_range,
        "department": department,
        "departments_set": departments_set,
        "dept_counts": dept_counts,
        "plan_counts": plan_counts,
        "plan_dept_counts": plan_dept_counts,
        "buckets": buckets,
        "ordered_keys": ordered_keys,
        "heatmap": heatmap,
        "target_year": target_year,
        "target_month": target_month,
        "days_in_target_month": days_in_target_month,
        "monthly_days": monthly_days,
        "yearly_months_days": yearly_months_days,
        "available_years": available_years,
        "user_scores": user_scores,
        "active_sessions": active_sessions,
        "total_sessions": total_sessions,
        **doc_state,
        **ops_state,
    })
    set_to_analytics_cache(cache_key, result)
    return result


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
