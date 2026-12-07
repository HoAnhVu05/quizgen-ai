# -*- coding: utf-8 -*-
"""
Quanta Admin AI Analyst Engine:
- Tổng hợp telemetry đa nguồn (auth.db, documents.db, exam.db, payment.db, ai_service.db, rag.db, support.db, admin.db + Health 9 Microservices).
- Chẩn đoán sâu 4 trụ cột với Google Gemini REST API (đa key pool, model fallback) + fallback phân tích định lượng thông minh.
- Hỗ trợ hỏi-đáp tương tác theo thời gian thực ngay trên số liệu hệ thống.
"""

import asyncio
import json
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..models import AdminAuditLogDB
from ..shared import (
    SERVICES_CONFIG,
    resolve_service_base_url,
    get_auth_connection,
    get_payment_connection,
    get_support_connection,
)
from .system_config import load_system_config

GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-flash-latest",
]

BLOOM_BENCHMARK = {
    "Nhận biết": 40.0,
    "Thông hiểu": 30.0,
    "Vận dụng": 20.0,
    "Phân tích": 10.0,
}


def _load_gemini_api_keys() -> List[str]:
    """Đọc pool Gemini API keys từ biến môi trường hoặc file .env gốc dự án."""
    raw = os.getenv("GEMINI_API_KEYS", "") or os.getenv("GEMINI_API_KEY", "")
    if not raw:
        try:
            root_env = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".env")
            )
            if os.path.exists(root_env):
                with open(root_env, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#") or "=" not in line:
                            continue
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip('"').strip("'")
                        if k in ("GEMINI_API_KEYS", "GEMINI_API_KEY") and v:
                            raw = v
                            if k == "GEMINI_API_KEYS":
                                break
        except Exception:
            pass
    return [k.strip() for k in raw.split(",") if k.strip()]


async def _probe_microservices_concurrent() -> List[Dict[str, Any]]:
    """Ping đồng thời các cổng 8000–8008 và đo độ trễ DB nội bộ thực tế cho cổng 8006."""
    async with httpx.AsyncClient(timeout=1.2) as client:
        async def _check_one(svc: Dict[str, Any]) -> Dict[str, Any]:
            if svc["port"] == 8006:
                t_self = time.perf_counter()
                ok = True
                try:
                    with get_auth_connection() as a_conn:
                        a_conn.execute("SELECT 1").fetchone()
                except Exception:
                    ok = False
                return {
                    "name": svc["name"],
                    "port": svc["port"],
                    "status": "healthy" if ok else "degraded",
                    "latencyMs": round((time.perf_counter() - t_self) * 1000, 1),
                }
            t0 = time.perf_counter()
            try:
                res = await client.get(f"{resolve_service_base_url(svc['port'])}/health")
                ms = round((time.perf_counter() - t0) * 1000, 1)
                return {
                    "name": svc["name"],
                    "port": svc["port"],
                    "status": "healthy" if res.status_code == 200 else "down",
                    "latencyMs": ms,
                }
            except Exception:
                return {
                    "name": svc["name"],
                    "port": svc["port"],
                    "status": "down",
                    "latencyMs": 0.0,
                }

        return list(await asyncio.gather(*[_check_one(s) for s in SERVICES_CONFIG]))


def build_full_telemetry_snapshot(
    charts: Dict[str, Any],
    services_health: List[Dict[str, Any]],
    db: Session,
) -> Dict[str, Any]:
    """Chuẩn hóa toàn bộ số liệu thực tế + tính điểm 4 trụ cột & độ lệch Bloom."""
    summary = charts.get("interactionSummary") or {}
    bloom_map = charts.get("bloomCounts") or {}
    peak = charts.get("heatmap") or {}

    total_users = 0
    locked_users = 0
    temp_locked_users = 0
    free_users = 0
    paid_users = 0
    roles_count: Dict[str, int] = {}
    lock_reasons: List[str] = []

    now_iso = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    users_sample: List[Dict[str, Any]] = []
    with get_auth_connection() as a_conn:
        a_conn.execute(
            "UPDATE users SET status='active', is_active=TRUE, lock_type=NULL, lock_reason=NULL, locked_until=NULL, locked_at=NULL "
            "WHERE lock_type='temporary' AND locked_until IS NOT NULL AND locked_until <= ?",
            (now_iso,),
        )
        a_conn.commit()
        for r in a_conn.execute(
            "SELECT id, email, full_name, role, status, is_active, plan_tier, department, lock_type, lock_reason "
            "FROM users ORDER BY updated_at DESC"
        ).fetchall():
            total_users += 1
            role = (r["role"] or "lecturer").lower()
            roles_count[role] = roles_count.get(role, 0) + 1
            if r["status"] == "locked" or not r["is_active"]:
                locked_users += 1
                if r["lock_type"] == "temporary":
                    temp_locked_users += 1
                if r["lock_reason"]:
                    lock_reasons.append(str(r["lock_reason"])[:80])
            tier = (r["plan_tier"] or "FREE").upper()
            if tier == "FREE":
                free_users += 1
            else:
                paid_users += 1
            if len(users_sample) < 25:
                users_sample.append({
                    "id": r["id"],
                    "email": r["email"],
                    "fullName": r["full_name"],
                    "role": role,
                    "status": r["status"] or ("active" if r["is_active"] else "locked"),
                    "lockType": r["lock_type"],
                    "planTier": tier,
                    "department": r["department"],
                })

    # Phễu chuyển đổi học thuật
    total_docs = int(summary.get("totalDocuments") or 0)
    total_chunks = int(summary.get("totalChunks") or 0)
    total_questions = int(summary.get("totalQuestions") or 0)
    total_exams = int(summary.get("totalExams") or 0)
    total_variants = int(summary.get("totalVariants") or 0)
    q_per_doc = round(total_questions / max(1, total_docs), 1) if total_docs else 0.0
    exams_per_user = round(total_exams / max(1, total_users), 1) if total_users else 0.0
    total_tokens = int(summary.get("totalTokens") or 0)
    tokens_per_question = round(total_tokens / max(1, total_questions), 1) if total_questions else 0.0

    # Phân tích độ lệch Ma trận Bloom 40-30-20-10
    bloom_total = sum(int(bloom_map.get(k) or 0) for k in BLOOM_BENCHMARK)
    bloom_comparison = []
    max_bloom_dev = 0.0
    for level, target_pct in BLOOM_BENCHMARK.items():
        cnt = int(bloom_map.get(level) or 0)
        actual_pct = round(cnt * 100.0 / bloom_total, 1) if bloom_total > 0 else 0.0
        diff = round(actual_pct - target_pct, 1)
        if bloom_total > 0:
            max_bloom_dev = max(max_bloom_dev, abs(diff))
        bloom_comparison.append({
            "level": level,
            "count": cnt,
            "actualPct": actual_pct,
            "targetPct": target_pct,
            "deltaPct": diff,
        })

    # Hạ tầng 9 microservices
    online_svcs = [s for s in services_health if s.get("status") == "healthy"]
    down_svcs = [s for s in services_health if s.get("status") != "healthy"]
    avg_svc_latency = round(
        sum(float(s.get("latencyMs") or 0) for s in online_svcs) / max(1, len(online_svcs)),
        1,
    ) if online_svcs else 0.0
    slowest_svc = max(online_svcs, key=lambda x: float(x.get("latencyMs") or 0), default=None)

    # Tài chính & Hỗ trợ
    pending_orders = int(summary.get("pendingOrders") or 0)
    completed_orders = int(summary.get("completedOrders") or 0)
    total_revenue = int(summary.get("totalRevenueVnd") or 0)
    paid_ratio_pct = round(paid_users * 100.0 / max(1, total_users), 1) if total_users else 0.0
    open_tickets = int(summary.get("openTickets") or 0)
    avg_csat = float(summary.get("avgCsatStars") or 0.0)
    feedback_cnt = int(summary.get("feedbacksCount") or 0)

    # Audit logs gần nhất + danh sách hành động thực tế (đơn chờ, ticket mở, system_config)
    recent_audits = db.execute(
        select(AdminAuditLogDB).order_by(desc(AdminAuditLogDB.timestamp)).limit(8)
    ).scalars().all()
    high_audit_cnt = sum(1 for lg in recent_audits if (lg.severity or "").lower() in ("high", "critical"))

    pending_orders_sample: List[Dict[str, Any]] = []
    try:
        p_conn = get_payment_connection()
        if p_conn:
            with p_conn:
                for pr in p_conn.execute(
                    "SELECT id, order_code, user_email, plan_name, amount_vnd, status, created_at "
                    "FROM orders WHERE status='PENDING' ORDER BY created_at DESC LIMIT 10"
                ).fetchall():
                    pending_orders_sample.append(dict(pr))
    except Exception:
        pass

    open_tickets_sample: List[Dict[str, Any]] = []
    try:
        s_conn = get_support_connection()
        if s_conn:
            with s_conn:
                for sr in s_conn.execute(
                    "SELECT id, ticket_code, user_email, subject, status, priority, category "
                    "FROM support_tickets WHERE status IN ('OPEN','IN_PROGRESS','WAITING_USER') "
                    "ORDER BY created_at DESC LIMIT 10"
                ).fetchall():
                    open_tickets_sample.append(dict(sr))
    except Exception:
        pass

    try:
        sys_cfg = load_system_config(db)
    except Exception:
        sys_cfg = {}

    # Tính điểm 4 trụ cột (0..100)
    infra_score = max(25, min(100, int(round(
        (len(online_svcs) / max(1, len(services_health))) * 80
        + (20 if avg_svc_latency <= 40 else (12 if avg_svc_latency <= 120 else 4))
    ))))
    academic_score = 55
    if total_docs > 0 and total_questions > 0:
        academic_score = 78
        if total_exams > 0:
            academic_score += 12
        if bloom_total > 0 and max_bloom_dev <= 15:
            academic_score += 10
        elif max_bloom_dev > 25:
            academic_score -= 10
    academic_score = max(20, min(100, academic_score))

    financial_score = 62
    if total_revenue > 0:
        financial_score += min(25, completed_orders * 8)
    if paid_ratio_pct >= 20:
        financial_score += 10
    if pending_orders > 0:
        financial_score -= min(18, pending_orders * 6)
    financial_score = max(25, min(100, financial_score))

    sec_score = 92
    if open_tickets > 0:
        sec_score -= min(25, open_tickets * 8)
    if high_audit_cnt > 2:
        sec_score -= 10
    if feedback_cnt > 0 and avg_csat < 4.0:
        sec_score -= 10
    sec_score = max(30, min(100, sec_score))

    overall_score = int(round((infra_score * 0.30) + (academic_score * 0.30) + (financial_score * 0.20) + (sec_score * 0.20)))
    risk_level = "low" if overall_score >= 82 else ("medium" if overall_score >= 65 else ("high" if overall_score >= 45 else "critical"))

    return {
        "range": charts.get("range", "7d"),
        "department": charts.get("department", "all"),
        "healthScore": overall_score,
        "riskLevel": risk_level,
        "pillarBaseline": {
            "infrastructure": infra_score,
            "academic": academic_score,
            "financial": financial_score,
            "security_support": sec_score,
        },
        "users": {
            "total": total_users,
            "locked": locked_users,
            "tempLocked": temp_locked_users,
            "free": free_users,
            "paid": paid_users,
            "paidRatioPct": paid_ratio_pct,
            "roles": roles_count,
            "activeSessions": int(summary.get("activeSessions") or 0),
            "lockReasonsSample": lock_reasons[:3],
        },
        "academic": {
            "totalDocuments": total_docs,
            "totalPages": int(summary.get("totalPages") or 0),
            "totalChunks": total_chunks,
            "totalVectors": int(summary.get("totalVectors") or 0),
            "totalQuestions": total_questions,
            "totalExams": total_exams,
            "totalVariants": total_variants,
            "questionsPerDoc": q_per_doc,
            "examsPerUser": exams_per_user,
            "avgRagLatencyMs": float(summary.get("avgRagLatencyMs") or 0.0),
            "totalAiJobs": int(summary.get("totalAiJobs") or 0),
            "totalTokens": total_tokens,
            "tokensPerQuestion": tokens_per_question,
            "totalCopilotMsgs": int(summary.get("totalCopilotMsgs") or 0),
            "bloomComparison": bloom_comparison,
            "maxBloomDeviationPct": round(max_bloom_dev, 1),
            "topDepartments": (charts.get("departmentBreakdown") or [])[:5],
            "topTextbooks": (charts.get("topTextbooks") or [])[:4],
        },
        "financials": {
            "totalRevenueVnd": total_revenue,
            "completedOrders": completed_orders,
            "pendingOrders": pending_orders,
            "planBreakdown": charts.get("planBreakdown") or {},
        },
        "supportAndCommunity": {
            "totalTickets": int(summary.get("totalTickets") or 0),
            "openTickets": open_tickets,
            "avgCsatStars": avg_csat,
            "feedbacksCount": feedback_cnt,
            "forumPostsCount": int(summary.get("forumPostsCount") or 0),
            "qgroupsCount": int(summary.get("qgroupsCount") or 0),
            "qgroupMessagesCount": int(summary.get("qgroupMessagesCount") or 0),
        },
        "infrastructure": {
            "onlineCount": len(online_svcs),
            "totalServices": len(services_health),
            "avgLatencyMs": avg_svc_latency,
            "downServices": [f"{s['name']}:{s['port']}" for s in down_svcs],
            "slowestService": f"{slowest_svc['name']} ({slowest_svc['latencyMs']}ms)" if slowest_svc else "N/A",
            "peakWindow": f"{peak.get('peakDay', 'Thứ 2')} {int(peak.get('peakHour', 9)):02d}:00 ({peak.get('peakActivityCount', 0)} tác vụ)",
        },
        "recentAudits": [
            {
                "action": lg.action,
                "actor": lg.actor_email,
                "severity": lg.severity,
                "detail": (lg.detail or "")[:120],
            }
            for lg in recent_audits[:5]
        ],
        "actionableEntities": {
            "usersSample": users_sample,
            "pendingOrdersSample": pending_orders_sample,
            "openTicketsSample": open_tickets_sample,
            "systemConfig": sys_cfg,
        },
    }


async def _call_gemini_rest(
    prompt: str,
    expect_json: bool = True,
    temperature: float = 0.25,
) -> Tuple[Optional[str], Optional[str], float]:
    """Gọi Google Gemini REST API với xoay vòng key & model fallback."""
    keys = _load_gemini_api_keys()
    if not keys:
        return None, None, 0.0

    payload: Dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": 2048,
        },
    }
    if expect_json:
        payload["generationConfig"]["responseMimeType"] = "application/json"

    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=12.0) as client:
        for model in GEMINI_MODELS:
            for key in keys[:3]:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                try:
                    res = await client.post(url, json=payload)
                    if res.status_code == 200:
                        data = res.json()
                        candidates = data.get("candidates") or []
                        if candidates:
                            parts = (candidates[0].get("content") or {}).get("parts") or []
                            text = "".join(str(p.get("text") or "") for p in parts).strip()
                            if text:
                                return text, model, round((time.perf_counter() - t0) * 1000, 1)
                    elif res.status_code in (400, 404):
                        # Model or schema issue -> try next model
                        break
                except Exception:
                    continue
    return None, None, round((time.perf_counter() - t0) * 1000, 1)


def _extract_json_block(raw: str) -> Optional[Dict[str, Any]]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                obj = json.loads(cleaned[start : end + 1])
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
    return None


def _build_deterministic_deep_fallback(snap: Dict[str, Any]) -> Dict[str, Any]:
    """Bộ phân tích định lượng sâu 4 trụ cột khi Gemini API ngoại tuyến hoặc hết quota."""
    users = snap["users"]
    acad = snap["academic"]
    fin = snap["financials"]
    sup = snap["supportAndCommunity"]
    infra = snap["infrastructure"]
    scores = snap["pillarBaseline"]

    insights: List[Dict[str, Any]] = []

    if infra["downServices"]:
        insights.append({
            "severity": "critical",
            "category": "Hạ tầng",
            "title": f"Phát hiện {len(infra['downServices'])} Microservice ngoại tuyến",
            "detail": f"Dịch vụ ngưng phản hồi: {', '.join(infra['downServices'])}. Các luồng nghiệp vụ phụ thuộc có thể bị gián đoạn.",
            "impactMetric": f"{infra['onlineCount']}/{infra['totalServices']} Online",
            "recommendedAction": "Mở tab Trạng thái Dịch vụ để kiểm tra log cổng và khởi động lại service bị ngắt.",
            "targetTab": "services",
        })
    else:
        insights.append({
            "severity": "success",
            "category": "Hạ tầng",
            "title": f"Cụm {infra['onlineCount']}/{infra['totalServices']} Microservices vận hành ổn định",
            "detail": f"Độ trễ trung bình đạt {infra['avgLatencyMs']}ms; dịch vụ chậm nhất là {infra['slowestService']}. RAG Search trung bình {acad['avgRagLatencyMs']}ms.",
            "impactMetric": f"TB {infra['avgLatencyMs']}ms",
            "recommendedAction": "Duy trì lịch dọn cache định kỳ và theo dõi tải vào khung cao điểm " + infra["peakWindow"] + ".",
            "targetTab": "services",
        })

    if acad["totalDocuments"] > 0 and acad["totalQuestions"] == 0:
        insights.append({
            "severity": "warning",
            "category": "Học thuật",
            "title": "Nghẽn phễu chuyển đổi Giáo trình → Câu hỏi AI",
            "detail": f"Hệ thống đã lập chỉ mục {acad['totalDocuments']} giáo trình ({acad['totalChunks']} chunks RAG) nhưng chưa ghi nhận câu hỏi nào được sinh.",
            "impactMetric": "0 câu hỏi",
            "recommendedAction": "Kiểm tra hàng đợi AI Jobs tại Tiến trình nền (NOC) và quota Gemini API.",
            "targetTab": "pipeline_monitor",
        })
    else:
        bloom_note = (
            f"Ma trận Bloom lệch tối đa {acad['maxBloomDeviationPct']}% so với chuẩn 40-30-20-10."
            if acad["maxBloomDeviationPct"] > 15
            else "Phân bổ Bloom bám sát chuẩn khảo thí 40-30-20-10."
        )
        insights.append({
            "severity": "warning" if acad["maxBloomDeviationPct"] > 20 else "success",
            "category": "Học thuật",
            "title": f"Hiệu suất tạo đề: {acad['questionsPerDoc']} câu/giáo trình",
            "detail": f"Đã sinh {acad['totalQuestions']} câu hỏi thành {acad['totalExams']} đề thi ({acad['totalVariants']} mã đề) với mức tiêu thụ {acad['tokensPerQuestion']} tokens/câu. {bloom_note}",
            "impactMetric": f"{acad['totalExams']} đề • {acad['totalVariants']} mã",
            "recommendedAction": "Rà soát ngân hàng câu hỏi theo cấp độ Bloom để cân bằng tỷ lệ Vận dụng & Vận dụng cao.",
            "targetTab": "exams",
        })

    if fin["pendingOrders"] > 0:
        insights.append({
            "severity": "warning",
            "category": "Tài chính",
            "title": f"Có {fin['pendingOrders']} đơn nâng cấp VietQR đang chờ đối soát",
            "detail": f"Doanh thu đã xác nhận đạt {fin['totalRevenueVnd']:,}đ từ {fin['completedOrders']} đơn; tỷ lệ tài khoản trả phí hiện đạt {users['paidRatioPct']}% ({users['paid']}/{users['total']}).",
            "impactMetric": f"{fin['totalRevenueVnd']:,}đ",
            "recommendedAction": "Mở mục Gói cước & Doanh thu để duyệt đơn VietQR tồn đọng và kích hoạt quyền lợi cho giảng viên.",
            "targetTab": "payments",
        })
    else:
        insights.append({
            "severity": "info" if users["paidRatioPct"] < 25 else "success",
            "category": "Tài chính",
            "title": f"Tỷ lệ chuyển đổi trả phí đạt {users['paidRatioPct']}% ({fin['totalRevenueVnd']:,}đ)",
            "detail": f"Hiện có {users['free']}/{users['total']} tài khoản đang dùng gói FREE và {users['paid']} tài khoản trả phí.",
            "impactMetric": f"{users['paid']}/{users['total']} Paid",
            "recommendedAction": "Xem xét phát hành mã ưu đãi học kỳ để kích cầu nâng cấp gói PRO/VIP.",
            "targetTab": "payments",
        })

    if sup["openTickets"] > 0 or users["locked"] > 0:
        insights.append({
            "severity": "critical" if sup["openTickets"] >= 3 else "warning",
            "category": "Vận hành & CSKH",
            "title": f"{sup['openTickets']} Ticket hỗ trợ mở • {users['locked']} tài khoản đang khóa",
            "detail": f"CSAT trung bình đạt {sup['avgCsatStars']}/5 sao ({sup['feedbacksCount']} đánh giá). Cộng đồng ghi nhận {sup['forumPostsCount']} bài diễn đàn và {sup['qgroupsCount']} nhóm Q-Group.",
            "impactMetric": f"CSAT {sup['avgCsatStars']}/5★",
            "recommendedAction": "Ưu tiên giải quyết ticket OPEN/IN_PROGRESS và kiểm tra thời hạn mở khóa tài khoản.",
            "targetTab": "support" if sup["openTickets"] > 0 else "users",
        })

    headline = (
        f"Điểm sức khỏe hệ thống đạt {snap['healthScore']}/100 ({snap['riskLevel'].upper()}): "
        f"{infra['onlineCount']}/{infra['totalServices']} dịch vụ trực tuyến, "
        f"{users['total']} tài khoản, {acad['totalExams']} đề thi và {fin['totalRevenueVnd']:,}đ doanh thu."
    )
    exec_summary = (
        f"Hệ thống QuizGen AI đang phục vụ {users['total']} người dùng ({users['activeSessions']} phiên hoạt động) "
        f"với cụm {infra['onlineCount']}/{infra['totalServices']} microservices độ trễ trung bình {infra['avgLatencyMs']}ms. "
        f"Phễu học thuật đã chuyển hóa {acad['totalDocuments']} giáo trình thành {acad['totalQuestions']} câu hỏi và {acad['totalExams']} đề thi "
        f"(khung giờ cao điểm: {infra['peakWindow']})."
    )

    return {
        "headline": headline,
        "executiveSummary": exec_summary,
        "pillarScores": [
            {"id": "infrastructure", "name": "Hạ tầng & AI", "score": scores["infrastructure"], "summary": f"{infra['onlineCount']}/{infra['totalServices']} service online • TB {infra['avgLatencyMs']}ms"},
            {"id": "academic", "name": "Học thuật & Bloom", "score": scores["academic"], "summary": f"{acad['questionsPerDoc']} câu/sách • Lệch Bloom {acad['maxBloomDeviationPct']}%"},
            {"id": "financial", "name": "Tài chính & Gói", "score": scores["financial"], "summary": f"{fin['totalRevenueVnd']:,}đ • {fin['pendingOrders']} đơn chờ"},
            {"id": "security_support", "name": "An ninh & CSKH", "score": scores["security_support"], "summary": f"{sup['openTickets']} ticket mở • {users['locked']} khóa"},
        ],
        "insights": insights,
        "actionPlan": [
            {"priority": "P0", "title": "Xử lý các Ticket hỗ trợ & Đơn VietQR tồn đọng" if (sup["openTickets"] or fin["pendingOrders"]) else "Giám sát SLA hạ tầng giờ cao điểm", "owner": "Admin / Vận hành", "expectedImpact": "Giảm thời gian chờ người dùng xuống < 15 phút", "targetTab": "support" if sup["openTickets"] else "payments"},
            {"priority": "P1", "title": "Tối ưu cân bằng ma trận Bloom 40-30-20-10", "owner": "Quản lý Khảo thí", "expectedImpact": "Nâng cao độ phân hóa đề thi cuối kỳ", "targetTab": "exams"},
            {"priority": "P2", "title": "Kích hoạt chiến dịch nâng cấp gói PRO cho nhóm FREE", "owner": "Tăng trưởng", "expectedImpact": "Tăng tỷ lệ chuyển đổi trả phí thêm +10–15%", "targetTab": "payments"},
        ],
        "suggestedQuestions": [
            "Khoa nào sử dụng hệ thống nhiều nhất và hiệu quả chuyển đổi ra sao?",
            "Ma trận Bloom hiện tại lệch chuẩn 40-30-20-10 ở mức nào?",
            "Rủi ro vận hành và điểm nghẽn lớn nhất hiện tại là gì?",
            "Đề xuất 3 hành động tăng doanh thu VietQR từ nhóm người dùng FREE",
        ],
    }


async def generate_executive_ai_insights(
    charts: Dict[str, Any],
    db: Session,
) -> Dict[str, Any]:
    """Chạy tổng hợp telemetry + gọi Google Gemini AI phân tích chuyên sâu cho Admin."""
    services_health = await _probe_microservices_concurrent()
    snap = build_full_telemetry_snapshot(charts, services_health, db)
    fallback = _build_deterministic_deep_fallback(snap)

    valid_tabs = "overview | pipeline_monitor | users | tokens | library | services | audit | exams | rbac | payments | themes | support"
    prompt = (
        "Bạn là **Quanta AI Chief System & Academic Analyst** — chuyên gia phân tích dữ liệu vận hành (CIO/CISO) và khảo thí đại học của nền tảng QuizGen AI.\n"
        "Dưới đây là SNAPSHOT DỮ LIỆU THỰC TẾ 100% từ 8 cơ sở dữ liệu và cụm 9 Microservices:\n"
        f"```json\n{json.dumps(snap, ensure_ascii=False)}\n```\n\n"
        "NHIỆM VỤ: Phân tích sắc bén, phát hiện bất thường, chỉ ra nguyên nhân gốc rễ và đề xuất hành động cụ thể bằng tiếng Việt tự nhiên.\n"
        "QUY TẮC BẮT BUỘC:\n"
        "- Mọi con số nêu ra PHẢI khớp chính xác tuyệt đối với JSON trên. KHÔNG bịa số.\n"
        "- Không nói chung chung vô bổ. Phải chỉ rõ sự thật từ số liệu (ví dụ: tỷ lệ lệch Bloom, đơn VietQR chờ duyệt, dịch vụ chậm nhất, khoa dẫn đầu, hiệu suất token/câu, ticket mở...).\n"
        f"- `targetTab` chỉ được lấy 1 trong các giá trị: {valid_tabs}.\n\n"
        "TRẢ VỀ DUY NHẤT 1 JSON OBJECT đúng schema sau:\n"
        "{\n"
        '  "headline": "1 câu kết luận đắt giá nhất tổng hợp tình trạng hệ thống",\n'
        '  "executiveSummary": "3-4 câu phân tích điều hành sâu sắc bao quát hạ tầng, học thuật, doanh thu và rủi ro",\n'
        '  "pillarScores": [\n'
        '    {"id": "infrastructure", "name": "Hạ tầng & AI", "score": 0-100, "summary": "nhận xét ngắn <= 14 từ"},\n'
        '    {"id": "academic", "name": "Học thuật & Bloom", "score": 0-100, "summary": "nhận xét ngắn <= 14 từ"},\n'
        '    {"id": "financial", "name": "Tài chính & Gói", "score": 0-100, "summary": "nhận xét ngắn <= 14 từ"},\n'
        '    {"id": "security_support", "name": "An ninh & CSKH", "score": 0-100, "summary": "nhận xét ngắn <= 14 từ"}\n'
        "  ],\n"
        '  "insights": [\n'
        '    {"severity": "critical|warning|success|info", "category": "Hạ tầng|Học thuật|Tài chính|An ninh & CSKH", "title": "Tiêu đề súc tích", "detail": "Phân tích chi tiết dựa trên số liệu thực", "impactMetric": "vd: 12.4ms hoặc 40%", "recommendedAction": "Hành động cụ thể", "targetTab": "..."}\n'
        "  ],\n"
        '  "actionPlan": [\n'
        '    {"priority": "P0|P1|P2", "title": "Việc cần làm ngay", "owner": "Vai trò phụ trách", "expectedImpact": "Tác động kỳ vọng", "targetTab": "..."}\n'
        "  ],\n"
        '  "suggestedQuestions": ["4 câu hỏi phân tích sâu gợi ý cho Admin bấm hỏi tiếp"]\n'
        "}"
    )

    raw_text, used_model, llm_latency = await _call_gemini_rest(prompt, expect_json=True, temperature=0.25)
    parsed = _extract_json_block(raw_text) if raw_text else None

    is_llm = False
    result_body = fallback
    if parsed and isinstance(parsed.get("insights"), list) and len(parsed["insights"]) > 0:
        is_llm = True
        result_body = {
            "headline": str(parsed.get("headline") or fallback["headline"]),
            "executiveSummary": str(parsed.get("executiveSummary") or fallback["executiveSummary"]),
            "pillarScores": parsed.get("pillarScores") if isinstance(parsed.get("pillarScores"), list) and len(parsed["pillarScores"]) == 4 else fallback["pillarScores"],
            "insights": parsed["insights"][:6],
            "actionPlan": parsed.get("actionPlan") if isinstance(parsed.get("actionPlan"), list) and len(parsed["actionPlan"]) > 0 else fallback["actionPlan"],
            "suggestedQuestions": parsed.get("suggestedQuestions") if isinstance(parsed.get("suggestedQuestions"), list) and len(parsed["suggestedQuestions"]) > 0 else fallback["suggestedQuestions"],
        }

    return {
        "status": "success",
        "generatedAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "healthScore": snap["healthScore"],
        "riskLevel": snap["riskLevel"],
        "headline": result_body["headline"],
        "executiveSummary": result_body["executiveSummary"],
        "pillarScores": result_body["pillarScores"],
        "insights": result_body["insights"],
        "actionPlan": result_body["actionPlan"],
        "suggestedQuestions": result_body["suggestedQuestions"],
        "telemetrySummary": snap,
        "metricsSnapshot": charts.get("interactionSummary") or {},
        "aiMeta": {
            "isLlmGenerated": is_llm,
            "model": used_model or "deterministic-telemetry-v2",
            "latencyMs": llm_latency,
            "engineLabel": f"Google {used_model}" if is_llm else "Bộ phân tích định lượng 4 trụ cột (Gemini chưa phản hồi)",
        },
    }


async def ask_admin_ai_analyst(
    question: str,
    charts: Dict[str, Any],
    history: Optional[List[Dict[str, str]]],
    db: Session,
) -> Dict[str, Any]:
    """Hỏi-đáp & Điều khiển Bàn tay ảo Quanta AI trên toàn bộ luồng Admin Portal."""
    services_health = await _probe_microservices_concurrent()
    snap = build_full_telemetry_snapshot(charts, services_health, db)
    history_lines = []
    for item in (history or [])[-6:]:
        role = "Admin" if item.get("role") == "user" else "Quanta AI"
        txt = str(item.get("content") or "").strip()[:500]
        if txt:
            history_lines.append(f"{role}: {txt}")

    admin_tools_spec = (
        "QUYỀN CAN THIỆP & BÀN TAY ẢO QUANTA ADMIN (`actions`):\n"
        "Bạn có toàn quyền điều hướng, trỏ spotlight lên giao diện và thực thi mọi luồng trong Admin khi Admin yêu cầu hoặc đồng ý thực hiện. Danh sách action type hợp lệ:\n"
        "1. `admin_navigate_tab`: payload={\"tab\": \"overview|pipeline_monitor|users|tokens|library|services|audit|exams|rbac|payments|themes|support|secret_command\", \"pointToSelector\": \"chuỗi CSS/text tùy chọn để trỏ\"}\n"
        "2. `admin_point_element`: payload={\"targetTab\": \"tab cần mở trước (nếu có)\", \"selector\": \"[data-testid='...'] hoặc văn bản nút/khu vực hiển thị\", \"label\": \"Tên phần đang trỏ\", \"click\": false, \"inputValue\": \"nếu cần điền chữ\"}\n"
        "3. `admin_inspect_user`: payload={\"userIdOrEmail\": \"id hoặc email người dùng trong usersSample\"} (Mở hồ sơ 360° người dùng)\n"
        "4. `admin_lock_user`: payload={\"userIdOrEmail\": \"id hoặc email\", \"lockType\": \"temporary|permanent\", \"durationMinutes\": 30, \"reason\": \"Lý do\"}\n"
        "5. `admin_unlock_user`: payload={\"userIdOrEmail\": \"id hoặc email\"}\n"
        "6. `admin_change_user_role`: payload={\"userIdOrEmail\": \"id hoặc email\", \"role\": \"lecturer|head_of_department|admin\"}\n"
        "7. `admin_approve_order`: payload={\"orderIdOrCode\": \"id hoặc order_code hoặc user_email trong pendingOrdersSample\"} (Duyệt đơn VietQR)\n"
        "8. `admin_reject_order`: payload={\"orderIdOrCode\": \"...\", \"reason\": \"Lý do từ chối\"}\n"
        "9. `admin_resolve_ticket`: payload={\"ticketIdOrCode\": \"id hoặc ticket_code trong openTicketsSample\", \"status\": \"IN_PROGRESS|RESOLVED|CLOSED\", \"replyMessage\": \"Nội dung phản hồi gửi khách nếu có\"}\n"
        "10. `admin_update_config`: payload={\"registration_open\": bool, \"peak_hour_mode\": bool, \"default_ai_model\": \"gemini-2.5-flash|gemini-2.5-pro|gemini-1.5-pro\", \"max_upload_mb\": 25|50|100}\n"
        "11. `admin_toggle_feature`: payload={\"feature\": \"forum_enabled|qgroup_enabled|payments_enabled|ai_copilot_enabled|qti_export_enabled\", \"enabled\": true|false}\n"
        "12. `admin_clear_cache`: payload={}\n"
        "13. `admin_activate_theme`: payload={\"themeId\": \"default|tet|summer|autumn|winter|victory_30_4|national_day_2_9\"}\n"
        "14. `admin_ping_services`: payload={\"openModal\": true}\n\n"
        "MỘT SỐ VÙNG & TESTID CHUẨN TRÊN GIAO DIỆN ĐỂ TRỎ (`selector`):\n"
        "- Cài đặt vận hành / giờ cao điểm / model AI / cổng đăng ký / phân hệ: `Cài đặt vận hành hệ thống`, `Bật chế độ giờ cao điểm`, `Đang mở (Tự do)`, `Diễn đàn`, `Nhóm Q-Group`, `Thanh toán VietQR`, `Quanta AI Copilot`, `Xuất QTI LMS`, `Dọn dẹp bộ nhớ đệm`\n"
        "- Trạng thái dịch vụ: `Trạng thái các dịch vụ hệ thống`, `Kiểm tra chi tiết`\n"
        "- Thanh lọc & xuất báo cáo: `[data-testid='admin-filter-export-excel-btn']`, `[data-testid='admin-filter-refresh-btn']`\n"
        "- Điều hướng nhanh: `Đề thi & Giáo trình`, `Người dùng`, `Gói cước & Doanh thu`\n"
    )

    prompt = (
        "Bạn là **Quanta AI Chief Admin Agent** — trợ lý điều hành toàn quyền của Admin trong QuizGen AI (vừa phân tích sâu số liệu thực tế, vừa có Bàn tay ảo trỏ và thao tác mọi luồng Admin).\n"
        "DỮ LIỆU HỆ THỐNG THỰC TẾ HIỆN TẠI (gồm cả `actionableEntities` để lấy đúng ID/email/mã đơn/ticket):\n"
        f"```json\n{json.dumps(snap, ensure_ascii=False)}\n```\n\n"
        f"{admin_tools_spec}\n"
        + ("LỊCH SỬ TRAO ĐỔI GẦN ĐÂY:\n" + "\n".join(history_lines) + "\n\n" if history_lines else "")
        + f"YÊU CẦU / CÂU HỎI CỦA ADMIN: {question}\n\n"
        "QUY TẮC:\n"
        "- Nếu Admin hỏi số liệu/phân tích: trả lời súc tích bằng Markdown với con số thật 100%, gợi ý `recommendedTab` & có thể kèm 1 action `admin_point_element` hoặc `admin_navigate_tab` với `autoExecute: false` để Admin bấm xem ngay.\n"
        "- Nếu Admin ra lệnh thao tác / điều hướng / trỏ tới / bật-tắt / khóa-mở khóa / duyệt đơn / xử lý ticket / đổi theme / dọn cache / kiểm tra dịch vụ: trả về đúng danh sách `actions` tương ứng với `autoExecute: true` để Quanta thực thi và trỏ Bàn tay ảo ngay lập tức.\n"
        "- Nếu thiếu đối tượng cụ thể (vd không rõ email nào cần khóa) hoặc không tìm thấy trong `actionableEntities`, hỏi lại rõ và đặt `actions: []`.\n"
        "TRẢ VỀ JSON OBJECT:\n"
        "{\n"
        '  "answer": "...nội dung markdown trả lời Admin...",\n'
        '  "recommendedTab": "tên tab hoặc null",\n'
        '  "followUps": ["2 câu hỏi/lệnh gợi ý tiếp theo"],\n'
        '  "actions": [{"type": "...", "label": "Nhãn ngắn tiếng Việt", "payload": {...}, "autoExecute": true}]\n'
        "}"
    )

    raw_text, used_model, llm_latency = await _call_gemini_rest(prompt, expect_json=True, temperature=0.25)
    parsed = _extract_json_block(raw_text) if raw_text else None
    if parsed and parsed.get("answer"):
        actions = parsed.get("actions") if isinstance(parsed.get("actions"), list) else []
        return {
            "status": "success",
            "answer": str(parsed["answer"]),
            "recommendedTab": parsed.get("recommendedTab"),
            "followUps": parsed.get("followUps") if isinstance(parsed.get("followUps"), list) else [],
            "actions": actions,
            "model": used_model or "gemini",
            "latencyMs": llm_latency,
            "isLlmGenerated": True,
        }

    # Fallback trả lời trực tiếp dựa trên snapshot thật
    u, a, f, i, s = snap["users"], snap["academic"], snap["financials"], snap["infrastructure"], snap["supportAndCommunity"]
    fallback_answer = (
        f"Hiện tại Gemini API chưa phản hồi trực tiếp, dưới đây là tổng hợp số liệu thực tế cho câu hỏi của bạn:\n\n"
        f"- **Hạ tầng & Hiệu năng:** {i['onlineCount']}/{i['totalServices']} microservices online (TB **{i['avgLatencyMs']}ms**), dịch vụ chậm nhất: **{i['slowestService']}**, khung cao điểm: **{i['peakWindow']}**.\n"
        f"- **Người dùng & Tài chính:** **{u['total']}** tài khoản ({u['locked']} khóa, **{u['paidRatioPct']}%** trả phí), doanh thu VietQR **{f['totalRevenueVnd']:,}đ**, **{f['pendingOrders']}** đơn chờ duyệt.\n"
        f"- **Học thuật & Bloom:** **{a['totalDocuments']}** giáo trình → **{a['totalQuestions']}** câu hỏi → **{a['totalExams']}** đề thi (**{a['totalVariants']}** mã đề). Độ lệch Bloom tối đa: **{a['maxBloomDeviationPct']}%**.\n"
        f"- **Hỗ trợ CSKH:** **{s['openTickets']}** ticket đang mở, CSAT trung bình **{s['avgCsatStars']}/5★**."
    )
    return {
        "status": "success",
        "answer": fallback_answer,
        "recommendedTab": "overview",
        "followUps": [],
        "actions": [],
        "model": "deterministic-telemetry-v2",
        "latencyMs": llm_latency,
        "isLlmGenerated": False,
    }
