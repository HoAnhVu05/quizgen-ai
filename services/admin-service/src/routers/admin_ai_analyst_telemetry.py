# -*- coding: utf-8 -*-
"""Telemetry snapshot builder & microservice health prober for Admin AI Analyst."""

from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..models import AdminAuditLogDB
from ..shared import (
    SERVICES_CONFIG,
    get_auth_connection,
    get_payment_connection,
    get_support_connection,
    resolve_service_base_url,
)
from .system_config import load_system_config

BLOOM_BENCHMARK = {
    "Nhận biết": 40.0,
    "Thông hiểu": 30.0,
    "Vận dụng": 20.0,
    "Phân tích": 10.0,
}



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

