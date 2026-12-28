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


from .admin_ai_analyst_telemetry import (
    BLOOM_BENCHMARK,
    _probe_microservices_concurrent,
    build_full_telemetry_snapshot,
)
from .admin_ai_analyst_engine import (
    GEMINI_MODELS,
    _build_deterministic_deep_fallback,
    _call_gemini_rest,
    _extract_json_block,
    _load_gemini_api_keys,
)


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
        "10. `admin_update_config`: payload={\"registration_open\": bool, \"peak_hour_mode\": bool, \"default_ai_model\": \"gemini-3-flash-preview|gemini-2.5-flash|gemini-2.5-pro|gemini-3.1-flash-lite-preview\", \"max_upload_mb\": 25|50|100}\n"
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
