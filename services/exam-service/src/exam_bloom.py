# -*- coding: utf-8 -*-
"""Bloom taxonomy analytics computation for exam-service."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import BloomLevelStat, BloomTaxonomyResponse, QuestionDB

# Thang đo chuẩn mực sư phạm Bloom (40% - 30% - 20% - 10%)
BLOOM_LEVEL_STANDARDS = {
    "Nhận biết": {
        "english": "Remember",
        "targetPercentage": 40.0,
        "color": "#38bdf8",
        "badgeColor": "text-sky-400 bg-sky-500/10 border-sky-500/20"
    },
    "Thông hiểu": {
        "english": "Understand",
        "targetPercentage": 30.0,
        "color": "#2dd4bf",
        "badgeColor": "text-teal-400 bg-teal-500/10 border-teal-500/20"
    },
    "Vận dụng": {
        "english": "Apply",
        "targetPercentage": 20.0,
        "color": "#fbbf24",
        "badgeColor": "text-amber-400 bg-amber-500/10 border-amber-500/20"
    },
    "Phân tích": {
        "english": "Analyze",
        "targetPercentage": 10.0,
        "color": "#c084fc",
        "badgeColor": "text-purple-400 bg-purple-500/10 border-purple-500/20"
    }
}


def calculate_bloom_taxonomy_stats(
    db: Session,
    status: Optional[str] = None,
    document_id: Optional[str] = None,
    chapter: Optional[str] = None
) -> Dict[str, Any]:
    """[SCRUM-58] Thuật toán tính toán phân bổ tỷ lệ nhận thức Bloom toàn diện kèm khuyến nghị sư phạm AI"""
    query = db.query(QuestionDB)
    if status and status != "all":
        query = query.filter(QuestionDB.status == status)
    if document_id:
        query = query.filter(QuestionDB.document_id == document_id)
    if chapter:
        query = query.filter(QuestionDB.chapter.ilike(f"%{chapter}%"))

    all_questions = query.all()
    total_count = len(all_questions)

    # Đếm theo từng mức độ nhận thức
    counts: Dict[str, int] = {lvl: 0 for lvl in BLOOM_LEVEL_STANDARDS}
    for q in all_questions:
        lvl = q.bloom_level
        if lvl in counts:
            counts[lvl] += 1
        elif lvl:
            for standard_lvl in BLOOM_LEVEL_STANDARDS:
                if standard_lvl.lower() in lvl.lower():
                    counts[standard_lvl] += 1
                    break

    distribution = {}
    base_divisor = total_count if total_count > 0 else 1
    for lvl, std in BLOOM_LEVEL_STANDARDS.items():
        c = counts[lvl]
        pct = round((c / base_divisor) * 100, 1) if total_count > 0 else 0.0
        deviation = round(pct - std["targetPercentage"], 1)
        distribution[lvl] = {
            "level": lvl,
            "english": std["english"],
            "count": c,
            "percentage": pct,
            "targetPercentage": std["targetPercentage"],
            "deviation": deviation,
            "color": std["color"],
            "badgeColor": std["badgeColor"]
        }

    # Tổng hợp mức độ tư duy cơ bản (Nhận biết + Thông hiểu) và nâng cao (Vận dụng + Phân tích)
    basic_count = counts["Nhận biết"] + counts["Thông hiểu"]
    advanced_count = counts["Vận dụng"] + counts["Phân tích"]
    basic_pct = round((basic_count / base_divisor) * 100, 1) if total_count > 0 else 0.0
    advanced_pct = round((advanced_count / base_divisor) * 100, 1) if total_count > 0 else 0.0

    if 65.0 <= basic_pct <= 75.0:
        balance_status = "optimal"
        balance_label = "Chuẩn mực cân bằng sư phạm (65% - 75% cơ bản)"
    elif basic_pct > 75.0:
        balance_status = "skewed_basic"
        balance_label = "Thiên về kiến thức nền tảng & ghi nhớ (> 75%)"
    else:
        balance_status = "skewed_advanced"
        balance_label = "Độ phân hóa cao, nhiều câu hỏi vận dụng (> 35%)"

    # Khuyến nghị sư phạm AI
    if total_count == 0:
        rec = "Chưa có câu hỏi nào trong tập dữ liệu lọc. Khuyến nghị nạp giáo trình và sinh tự động câu hỏi bằng RAG."
    elif counts["Phân tích"] == 0:
        rec = (
            f"Ma trận hiện tại có {basic_pct}% câu hỏi cơ bản và {advanced_pct}% câu hỏi nâng cao. "
            "Cần sinh bổ sung thêm các câu hỏi mức độ 'Phân tích' để đáp ứng chuẩn đầu ra kỳ thi kết thúc học phần."
        )
    elif basic_pct > 75.0:
        needed_adv = max(1, round(total_count * 0.15))
        rec = (
            f"Tỷ lệ nhận thức đang tập trung nhiều vào mức độ ghi nhớ ({basic_pct}%). "
            f"Khuyến nghị bổ sung khoảng {needed_adv} câu hỏi Vận dụng & Tình huống thực tiễn để tăng tính phân loại thí sinh."
        )
    else:
        rec = (
            f"Ma trận nhận thức đạt tỷ lệ chuẩn mực sư phạm ({basic_pct}% cơ bản - {advanced_pct}% nâng cao). "
            "Rất phù hợp để tổ chức thi đánh giá năng lực toàn diện hoặc thi kết thúc học phần."
        )

    return {
        "totalQuestions": total_count,
        "filter": {
            "status": status or "all",
            "documentId": document_id,
            "chapter": chapter
        },
        "distribution": {
            "nhanBiet": distribution["Nhận biết"],
            "thongHieu": distribution["Thông hiểu"],
            "vanDung": distribution["Vận dụng"],
            "phanTich": distribution["Phân tích"]
        },
        "summary": {
            "basicCount": basic_count,
            "basicPercentage": basic_pct,
            "advancedCount": advanced_count,
            "advancedPercentage": advanced_pct,
            "balanceStatus": balance_status,
            "balanceLabel": balance_label
        },
        "pedagogicalRecommendation": rec,
        "generatedAt": datetime.now(timezone.utc).replace(tzinfo=None).strftime("%H:%M:%S %d/%m/%Y")
    }
