# -*- coding: utf-8 -*-
"""Deterministic quantitative fallback & Gemini REST helpers for Admin AI Analyst."""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-flash-latest",
]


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

