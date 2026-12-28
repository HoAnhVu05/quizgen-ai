import json
from datetime import datetime, timezone
from typing import Dict, Optional
from fastapi import APIRouter, HTTPException

from ..shared import (
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_from_analytics_cache,
    set_to_analytics_cache,
)

router = APIRouter()

_BLOOM_CANONICAL_MAP = {
    "nhận biết": "Nhận biết",
    "nhớ": "Nhận biết",
    "remember": "Nhận biết",
    "thông hiểu": "Thông hiểu",
    "hiểu": "Thông hiểu",
    "understand": "Thông hiểu",
    "vận dụng": "Vận dụng",
    "áp dụng": "Vận dụng",
    "apply": "Vận dụng",
    "phân tích": "Phân tích",
    "analyze": "Phân tích",
    "analyse": "Phân tích",
}


def _normalize_bloom_label(level: Optional[str]) -> Optional[str]:
    key = str(level or "").strip().lower()
    if not key:
        return None
    if key in _BLOOM_CANONICAL_MAP:
        return _BLOOM_CANONICAL_MAP[key]
    for pattern, canonical in _BLOOM_CANONICAL_MAP.items():
        if pattern in key:
            return canonical
    return None


@router.get("/exams/compliance")
def get_exam_compliance():
    """Kiểm toán tuân thủ đề thi & ngân hàng câu hỏi từ dữ liệu thực tế exam.db"""
    exams_list = []
    bloom_counts = {"Nhận biết": 0, "Thông hiểu": 0, "Vận dụng": 0, "Phân tích": 0}
    total_q = 0

    user_map = {}
    user_dept_map = {}
    try:
        a_conn = get_auth_connection()
        if a_conn:
            with a_conn:
                for ur in a_conn.execute("SELECT id, full_name, email, department FROM users").fetchall():
                    user_map[ur["id"]] = ur["full_name"] or ur["email"]
                    if ur["department"]:
                        user_dept_map[ur["id"]] = ur["department"]
    except Exception as e:
        print(f"[ADMIN EXAMS] Warning user_map: {e}")

    latest_exam_year_dt = None
    try:
        e_conn = get_exam_connection()
        if e_conn:
            with e_conn:
                variant_counts_map: Dict[str, int] = {}
                for vr in e_conn.execute("SELECT exam_id, COUNT(*) AS cnt FROM exam_variants GROUP BY exam_id").fetchall():
                    variant_counts_map[vr["exam_id"]] = int(vr["cnt"] or 0)

                question_bloom_map: Dict[str, str] = {}
                for qbm in e_conn.execute("SELECT id, bloom_level FROM questions").fetchall():
                    question_bloom_map[qbm["id"]] = str(qbm["bloom_level"] or "")

                e_rows = e_conn.execute("""
                    SELECT id, user_id, title, subject, faculty, university, duration_minutes, exam_codes, selected_question_ids, format, created_at
                    FROM exams
                    ORDER BY created_at DESC
                    LIMIT 100
                """).fetchall()
                for r in e_rows:
                    exam_codes_list = []
                    if r["exam_codes"]:
                        try:
                            exam_codes_list = json.loads(r["exam_codes"]) if isinstance(r["exam_codes"], str) else r["exam_codes"]
                        except Exception:
                            exam_codes_list = []

                    q_ids = []
                    if r["selected_question_ids"]:
                        try:
                            q_ids = json.loads(r["selected_question_ids"]) if isinstance(r["selected_question_ids"], str) else r["selected_question_ids"]
                        except Exception:
                            q_ids = []

                    if latest_exam_year_dt is None and r["created_at"]:
                        try:
                            latest_exam_year_dt = datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")).replace(tzinfo=None)
                        except Exception:
                            pass

                    lecturer_name = user_map.get(r["user_id"], f"Giảng viên ({r['user_id']})" if r["user_id"] else "Chưa xác định")
                    variants_count = variant_counts_map.get(r["id"], len(exam_codes_list))
                    export_fmt = (r["format"] or "docx").lower()

                    valid_q_bloom = sum(
                        1 for qid in q_ids if _normalize_bloom_label(question_bloom_map.get(qid)) in bloom_counts
                    )
                    if len(q_ids) == 0:
                        exam_status = "draft"
                    elif valid_q_bloom == len(q_ids) and variants_count > 0:
                        exam_status = "compliant"
                    else:
                        exam_status = "review_needed"

                    exams_list.append({
                        "examId": r["id"],
                        "title": r["title"] or "ĐỀ KIỂM TRA HỌC PHẦN",
                        "courseName": r["subject"] or r["title"],
                        "faculty": r["faculty"] or user_dept_map.get(r["user_id"]) or "Chưa phân khoa",
                        "university": r["university"] or "",
                        "userId": r["user_id"],
                        "lecturer": lecturer_name,
                        "durationMinutes": r["duration_minutes"] or 0,
                        "questionCount": len(q_ids),
                        "variantsCount": variants_count,
                        "examCodes": exam_codes_list,
                        "format": export_fmt,
                        "approvedBy": lecturer_name,
                        "status": exam_status,
                        "createdAt": r["created_at"]
                    })

                q_rows = e_conn.execute("SELECT bloom_level, COUNT(*) as cnt FROM questions GROUP BY bloom_level").fetchall()
                for qr in q_rows:
                    level = _normalize_bloom_label(qr["bloom_level"])
                    count = qr["cnt"]
                    total_q += count
                    if level in bloom_counts:
                        bloom_counts[level] += count
    except Exception as e:
        print(f"[ADMIN EXAMS COMPLIANCE] Error: {e}")

    if total_q > 0:
        bloom_percent = {
            "remember": round((bloom_counts["Nhận biết"] / total_q) * 100, 1),
            "understand": round((bloom_counts["Thông hiểu"] / total_q) * 100, 1),
            "apply": round((bloom_counts["Vận dụng"] / total_q) * 100, 1),
            "analyze": round((bloom_counts["Phân tích"] / total_q) * 100, 1),
        }
    else:
        bloom_percent = {"remember": 0.0, "understand": 0.0, "apply": 0.0, "analyze": 0.0}

    valid_bloom_total = sum(bloom_counts.values())
    real_compliance = round((valid_bloom_total / total_q) * 100, 1) if total_q > 0 else 0.0

    ref_dt = latest_exam_year_dt or datetime.now(timezone.utc).replace(tzinfo=None)
    ay_start = ref_dt.year if ref_dt.month >= 8 else (ref_dt.year - 1)
    academic_year = f"{ay_start} - {ay_start + 1}"
    institutions = [ex["university"] for ex in exams_list if ex.get("university")]
    primary_institution = institutions[0] if institutions else "Hệ thống Quản trị QuizGen AI"

    return {
        "institution": primary_institution,
        "academicYear": academic_year,
        "complianceScore": f"{real_compliance}%",
        "totalExamsAudited": len(exams_list),
        "totalQuestionsAudited": total_q,
        "bloomDistribution": bloom_percent,
        "recentApprovals": exams_list
    }


@router.get("/exams/{exam_id}/details")
def get_exam_details(exam_id: str):
    """Chi tiết gói đề thi và các biến thể mã đề hoán vị từ exam.db"""
    try:
        e_conn = get_exam_connection()
        if not e_conn:
            raise HTTPException(status_code=500, detail="Không thể kết nối CSDL exam.db")
        with e_conn:
            exam_row = e_conn.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()
            if not exam_row:
                raise HTTPException(status_code=404, detail="Không tìm thấy đề thi trong exam.db")

            ex = dict(exam_row)
            if ex.get("exam_codes"):
                try:
                    ex["exam_codes"] = json.loads(ex["exam_codes"])
                except Exception:
                    pass
            if ex.get("selected_question_ids"):
                try:
                    ex["selected_question_ids"] = json.loads(ex["selected_question_ids"])
                except Exception:
                    pass

            var_rows = e_conn.execute("""
                SELECT id, exam_id, exam_code, answer_keys, file_path, created_at
                FROM exam_variants
                WHERE exam_id = ?
                ORDER BY exam_code ASC
            """, (exam_id,)).fetchall()

            variants = []
            for vr in var_rows:
                v = dict(vr)
                if v.get("answer_keys"):
                    try:
                        v["answer_keys"] = json.loads(v["answer_keys"]) if isinstance(v["answer_keys"], str) else v["answer_keys"]
                    except Exception:
                        pass
                variants.append(v)
            ex["variants"] = variants
            return ex
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/analytics/bloom-distribution")
def get_bloom_distribution(document_id: Optional[str] = None):
    """Thống kê phân bổ thang đo nhận thức Bloom từ CSDL thực tế kèm TTL cache."""
    cache_key = f"bloom_{document_id or 'all'}"
    cached_val = get_from_analytics_cache(cache_key)
    if cached_val:
        return {**cached_val, "cached": True}

    total_q = 0
    bloom_counts = {"Nhận biết": 0, "Thông hiểu": 0, "Vận dụng": 0, "Phân tích": 0}
    try:
        e_conn = get_exam_connection()
        if e_conn:
            with e_conn:
                if document_id:
                    rows = e_conn.execute(
                        "SELECT bloom_level, COUNT(*) as cnt FROM questions WHERE document_id = ? GROUP BY bloom_level",
                        (document_id,)
                    ).fetchall()
                else:
                    rows = e_conn.execute(
                        "SELECT bloom_level, COUNT(*) as cnt FROM questions GROUP BY bloom_level"
                    ).fetchall()

                for r in rows:
                    level = _normalize_bloom_label(r["bloom_level"])
                    cnt = r["cnt"]
                    total_q += cnt
                    if level in bloom_counts:
                        bloom_counts[level] += cnt
    except Exception as e:
        print(f"[BLOOM ANALYTICS] Error: {e}")

    if total_q > 0:
        pct = {
            "remember": round((bloom_counts["Nhận biết"] / total_q) * 100, 2),
            "understand": round((bloom_counts["Thông hiểu"] / total_q) * 100, 2),
            "apply": round((bloom_counts["Vận dụng"] / total_q) * 100, 2),
            "analyze": round((bloom_counts["Phân tích"] / total_q) * 100, 2),
        }
    else:
        pct = {"remember": 0.0, "understand": 0.0, "apply": 0.0, "analyze": 0.0}

    res_data = {
        "status": "success",
        "totalQuestions": total_q,
        "counts": bloom_counts,
        "percentages": pct,
        "standardRatio": {"remember": 40, "understand": 30, "apply": 20, "analyze": 10},
        "isPedagogicallyAligned": (pct["remember"] >= 30 and pct["understand"] >= 20),
        "source": "exams.v_bloom_distribution_stats"
    }
    set_to_analytics_cache(cache_key, res_data)
    return res_data


@router.get("/users/activity-summary")
def get_user_activity_summary(user_id: Optional[str] = None):
    """View tổng hợp 360 độ hoạt động người dùng kèm TTL cache."""
    cache_key = f"activity_{user_id or 'all'}"
    cached_val = get_from_analytics_cache(cache_key)
    if cached_val:
        return {**cached_val, "cached": True}

    summaries = []
    with get_auth_connection() as a_conn:
        query = "SELECT id, email, full_name, academic_title, university, department, role, is_active, status, created_at FROM users WHERE 1=1"
        params = []
        if user_id:
            query += " AND id = ?"
            params.append(user_id)
        else:
            query += " AND COALESCE(status, 'active') != 'deleted'"
        users = a_conn.execute(query, params).fetchall()

        d_conn = get_doc_connection()
        e_conn = get_exam_connection()

        for u in users:
            uid = u["id"]
            u_email = u["email"]

            doc_cnt = 0
            if d_conn:
                row = d_conn.execute(
                    "SELECT COUNT(*) FROM documents WHERE user_id IN (?, ?)", (uid, u_email)
                ).fetchone()
                doc_cnt = row[0] if row else 0

            exam_cnt = 0
            q_cnt = 0
            if e_conn:
                row_e = e_conn.execute(
                    "SELECT COUNT(*) FROM exams WHERE user_id IN (?, ?)", (uid, u_email)
                ).fetchone()
                exam_cnt = row_e[0] if row_e else 0

                row_q = e_conn.execute(
                    "SELECT COUNT(*) FROM questions WHERE created_by IN (?, ?)", (uid, u_email)
                ).fetchone()
                q_cnt = row_q[0] if row_q else 0

            summaries.append({
                "userId": uid,
                "email": u_email,
                "fullName": u["full_name"],
                "role": u["role"] or "lecturer",
                "isActive": bool(u["is_active"]),
                "status": u["status"] or "active",
                "totalDocuments": doc_cnt,
                "totalExams": exam_cnt,
                "totalQuestionsCreated": q_cnt,
                "lastActiveAt": u["created_at"] or "Vừa xong"
            })

    res_data = {
        "status": "success",
        "count": len(summaries),
        "summaries": summaries,
        "source": "auth.v_user_activity_summary"
    }
    set_to_analytics_cache(cache_key, res_data)
    return res_data
