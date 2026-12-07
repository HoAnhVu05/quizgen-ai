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
            for cr in d_conn.execute("SELECT document_id FROM document_chunks").fetchall():
                if cr["document_id"] in doc_ids_in_scope:
                    total_chunks += 1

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

    # Peak hour detection (Vietnam UTC+7)
    day_names = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "CN"]
    peak_val, peak_day, peak_hour = 0, 0, 0
    weekly_total = 0
    for d_idx in range(7):
        for h_idx in range(24):
            val = heatmap[d_idx][h_idx]
            weekly_total += val
            if val > peak_val:
                peak_val = val
                peak_day, peak_hour = d_idx, h_idx

    first_weekday = datetime(target_year, target_month, 1).weekday()
    monthly_total = sum(monthly_days)
    monthly_peak_day = 1
    monthly_peak_count = 0
    monthly_days_list = []
    for idx, cnt in enumerate(monthly_days):
        day_num = idx + 1
        wd = (first_weekday + idx) % 7
        monthly_days_list.append({
            "day": day_num,
            "date": f"{target_year:04d}-{target_month:02d}-{day_num:02d}",
            "label": f"{day_num:02d}/{target_month:02d}",
            "weekday": wd,
            "weekdayLabel": day_names[wd],
            "count": cnt,
        })
        if cnt > monthly_peak_count:
            monthly_peak_count = cnt
            monthly_peak_day = day_num

    yearly_months_list = []
    yearly_total = 0
    yearly_peak_label = f"01/01/{target_year}"
    yearly_peak_count = 0
    for m_idx, d_counts in enumerate(yearly_months_days):
        m_num = m_idx + 1
        m_tot = sum(d_counts)
        yearly_total += m_tot
        yearly_months_list.append({
            "month": m_num,
            "label": f"T{m_num}",
            "daysInMonth": len(d_counts),
            "total": m_tot,
            "days": d_counts,
        })
        for d_idx, cnt in enumerate(d_counts):
            if cnt > yearly_peak_count:
                yearly_peak_count = cnt
                yearly_peak_label = f"{d_idx + 1:02d}/{m_num:02d}/{target_year}"

    top_users = sorted(
        user_scores.values(),
        key=lambda x: (x["score"], x["exams"], x["documents"], x["questions"], x["sessions"]),
        reverse=True,
    )[:20]
    dept_breakdown = sorted(
        dept_counts.values(),
        key=lambda x: (x["users"] * 10 + x["exams"] * 3 + x["documents"] + x["questions"]),
        reverse=True,
    )
    for tb in top_textbooks:
        tid = tb["id"]
        q_cnt = doc_questions_map.get(tid, 0)
        j_cnt = doc_ai_jobs_map.get(tid, 0)
        r_cnt = doc_retrievals_map.get(tid, 0)
        tb["usage"] = max(int(tb.get("usage") or 0), j_cnt + r_cnt)
        tb["questionsCount"] = q_cnt
        tb["aiJobsCount"] = j_cnt
        tb["retrievalsCount"] = r_cnt
        tb["avgConfidence"] = (
            round(doc_conf_sum[tid] / doc_conf_cnt[tid], 1)
            if doc_conf_cnt.get(tid, 0) > 0
            else None
        )
    top_textbooks_sorted = sorted(
        top_textbooks,
        key=lambda x: (x["usage"], x["questionsCount"], x["pages"]),
        reverse=True,
    )[:20]
    total_plan_users = max(1, sum(plan_counts.values()))
    plan_concentrations = []
    for tier, total_cnt in sorted(plan_counts.items(), key=lambda kv: kv[1], reverse=True):
        by_dept_pairs = sorted(
            (plan_dept_counts.get(tier) or {}).items(),
            key=lambda kv: kv[1],
            reverse=True,
        )
        top_dept_name, top_dept_cnt = by_dept_pairs[0] if by_dept_pairs else ("Chưa phân khoa", 0)
        plan_concentrations.append({
            "tier": tier,
            "total": total_cnt,
            "percent": round((total_cnt / total_plan_users) * 100, 1),
            "topDepartment": top_dept_name,
            "topDepartmentCount": top_dept_cnt,
            "byDepartment": [{"department": dn, "count": dc} for dn, dc in by_dept_pairs],
        })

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
            "timezone": "Asia/Ho_Chi_Minh (UTC+7)",
            "days": day_names,
            "matrix": heatmap,
            "totalCount": weekly_total,
            "peakDay": day_names[peak_day],
            "peakHour": peak_hour,
            "peakActivityCount": peak_val,
            "monthly": {
                "year": target_year,
                "month": target_month,
                "daysInMonth": days_in_target_month,
                "firstWeekday": first_weekday,
                "days": monthly_days_list,
                "totalCount": monthly_total,
                "peakDateLabel": f"{monthly_peak_day:02d}/{target_month:02d}/{target_year}",
                "peakCount": monthly_peak_count,
            },
            "yearly": {
                "year": target_year,
                "availableYears": sorted(available_years),
                "months": yearly_months_list,
                "totalCount": yearly_total,
                "peakDateLabel": yearly_peak_label,
                "peakCount": yearly_peak_count,
            },
        },
        "topUsers": top_users,
        "topTextbooks": top_textbooks_sorted,
        "departmentBreakdown": dept_breakdown,
        "planBreakdown": plan_counts,
        "planConcentrations": plan_concentrations,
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
