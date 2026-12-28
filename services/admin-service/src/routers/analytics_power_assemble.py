# -*- coding: utf-8 -*-
"""Response formatter for admin dashboard charts endpoint."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict


def assemble_dashboard_charts_response(ctx: Dict[str, Any]) -> Dict[str, Any]:
    time_range = ctx['time_range']
    department = ctx['department']
    departments_set = ctx['departments_set']
    dept_counts = ctx['dept_counts']
    plan_counts = ctx['plan_counts']
    plan_dept_counts = ctx['plan_dept_counts']
    buckets = ctx['buckets']
    ordered_keys = ctx['ordered_keys']
    heatmap = ctx['heatmap']
    target_year = ctx['target_year']
    target_month = ctx['target_month']
    days_in_target_month = ctx['days_in_target_month']
    monthly_days = ctx['monthly_days']
    yearly_months_days = ctx['yearly_months_days']
    available_years = ctx['available_years']
    user_scores = ctx['user_scores']
    active_sessions = ctx['active_sessions']
    total_sessions = ctx['total_sessions']
    total_docs = ctx['total_docs']
    total_pages = ctx['total_pages']
    total_chunks = ctx['total_chunks']
    top_textbooks = ctx['top_textbooks']
    doc_questions_map = ctx['doc_questions_map']
    doc_ai_jobs_map = ctx['doc_ai_jobs_map']
    doc_retrievals_map = ctx['doc_retrievals_map']
    doc_conf_sum = ctx['doc_conf_sum']
    doc_conf_cnt = ctx['doc_conf_cnt']
    total_questions = ctx['total_questions']
    total_exams = ctx['total_exams']
    total_variants = ctx['total_variants']
    bloom_map = ctx['bloom_map']
    qtype_map = ctx['qtype_map']
    total_ai_jobs = ctx['total_ai_jobs']
    total_tokens = ctx['total_tokens']
    total_copilot_msgs = ctx['total_copilot_msgs']
    total_vectors = ctx['total_vectors']
    avg_rag_latency_ms = ctx['avg_rag_latency_ms']
    rag_tokens_used = ctx['rag_tokens_used']
    total_revenue = ctx['total_revenue']
    completed_orders = ctx['completed_orders']
    pending_orders = ctx['pending_orders']
    open_tickets = ctx['open_tickets']
    total_tickets = ctx['total_tickets']
    avg_csat = ctx['avg_csat']
    feedback_cnt = ctx['feedback_cnt']
    forum_posts_cnt = ctx['forum_posts_cnt']
    qgroups_cnt = ctx['qgroups_cnt']
    qgroup_msgs_cnt = ctx['qgroup_msgs_cnt']
    recent_logs = ctx['recent_logs']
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
