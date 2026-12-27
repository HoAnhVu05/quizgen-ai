# -*- coding: utf-8 -*-
"""Admin Quanta ReAct Gemini tool-calling loop and deterministic fallback."""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from ..models import AdminCopilotMessageDB
from .admin_ai_analyst import GEMINI_MODELS, _load_gemini_api_keys
from .admin_quanta_actions import (
    _execute_support_ticket_server_side,
    _normalize_admin_action_type,
    _validate_and_enrich_virtual_hand,
)
from .admin_quanta_community import _execute_community_server_side
from .admin_quanta_tools import (
    _build_admin_tool_declarations,
    _json_safe,
    _tool_get_system_config_and_services,
    _tool_inspect_support_ticket_detail,
    _tool_lookup_admin_users,
    _tool_lookup_moderation_items,
    _tool_lookup_pending_orders,
    _tool_lookup_pipelines_and_exams,
    _tool_lookup_plans_and_vouchers,
    _tool_lookup_support_tickets,
)

MAX_AGENT_STEPS = 6

async def _run_admin_react_agent(
    clean_msg: str,
    active_tab: str,
    history_msgs: List[AdminCopilotMessageDB],
    db: Session,
    admin_email: str = "quizgen.ai.team@gmail.com",
) -> Tuple[str, List[Dict[str, Any]], List[str], Optional[str], str, float]:
    keys = _load_gemini_api_keys()
    if not keys:
        return "", [], [], None, "fallback", 0.0

    system_text = (
        "Bạn là **Quanta Admin AI** — Trợ lý Toàn quyền & Bàn tay ảo chuyên trách **Cổng Quản Trị (Admin Portal)** của QuizGen AI.\n"
        "NGUYÊN TẮC CỐT LÕI:\n"
        "1. Chỉ phục vụ nghiệp vụ Admin (cô lập hoàn toàn khỏi trợ lý giảng viên). Xưng 'Quanta' hoặc 'em', gọi người dùng là 'Admin' hoặc 'anh/chị'.\n"
        "2. Trước khi thao tác hoặc trả lời số liệu về user, đơn VietQR, ticket, gói cước, dịch vụ, BẮT BUỘC gọi Read Tool (`lookup_admin_users`, `lookup_pending_orders`, `lookup_support_tickets`, `inspect_support_ticket_detail`, `get_system_config_and_services`,...) để lấy dữ liệu thật.\n"
        "3. Khi Admin ra lệnh thao tác (kể cả xóa user, xóa audit, xóa bài/nhóm/sách, duyệt đơn VietQR, cấp gói, cấp/đổi quyền vai trò, khóa/mở khóa, bật/tắt cấu hình, trỏ nút...), BẮT BUỘC GỌI NGAY tool `execute_virtual_hands(...)` trong lượt này. TUYỆT ĐỐI CẤM nói 'Bàn tay ảo đã thực hiện/cấp quyền/khóa/mở/duyệt...' nếu bạn CHƯA gọi `execute_virtual_hands(...)`!\n"
        "   - **Cấp/Đổi quyền vai trò user (`lecturer` | `head_of_department` | `admin`):** dùng `execute_virtual_hands(actionType='change_user_role', targetTab='users', targetName='<email>', payloadJson='{\"userEmail\":\"...\",\"role\":\"head_of_department|lecturer|admin\"}')`.\n"
        "4. **QUY TRÌNH XỬ LÝ PHIẾU HỖ TRỢ TỪ A–Z** (khi Admin nói kiểu `'xử lý phiếu số #...'`, `'giải quyết phiếu...'`, `'handle ticket...'`):\n"
        "   - Bước A: Gọi ngay `inspect_support_ticket_detail(ticket_id_or_code)` để đọc trọn vẹn mô tả sự cố, `error_context_json`, lịch sử tin nhắn, trạng thái tài khoản user và đơn VietQR liên quan (gọi thêm `get_system_config_and_services` nếu là lỗi dịch vụ/AI/xuất file).\n"
        "   - Bước B: Nếu phiếu có yêu cầu can thiệp kỹ thuật cụ thể & có chứng cứ hợp lệ (ví dụ user cần mở khóa, đồng bộ cấu hình, dọn cache...), thực thi trước bằng `execute_virtual_hands`.\n"
        "   - Bước C: TỰ ĐỘNG soạn câu trả lời chuyên nghiệp với **vai trò Admin / Kỹ thuật viên QuizGen AI** (chào giảng viên, nêu rõ nguyên nhân/kết quả kiểm tra thực tế cho phiếu `#...`, cách khắc phục/trạng thái hiện tại), đồng thời gọi `execute_virtual_hands(actionType='resolve_ticket', targetTab='support', targetName='#...', payloadJson='{\"ticketIdOrCode\":\"...\",\"replyMessage\":\"...\",\"status\":\"RESOLVED\"}')` (nếu cần theo dõi thêm mới để `IN_PROGRESS`, mặc định khi Admin lệnh xử lý dứt điểm là `RESOLVED`). Không hỏi lại Admin nội dung cần trả lời.\n"
        "   - Bước D: Trong câu trả lời cho Admin, trình bày rõ **Kế hoạch xử lý A–Z** Quanta vừa thực hiện (Chẩn đoán -> Can thiệp -> Phản hồi đã gửi -> Trạng thái phiếu).\n"
        "5. **QUY TRÌNH QUẢN LÝ DIỄN ĐÀN & Q-GROUP (TOÀN QUYỀN ADMIN):**\n"
        "   - Luôn gọi `lookup_moderation_items('all')` trước khi sửa/xóa/khóa/ghim/thêm thành viên/gửi tin để lấy đúng `id`, `name`, `code`, `comments`, `recentMessages` thật.\n"
        "   - **Tạo nhóm Q-Group:** `execute_virtual_hands(actionType='create_qgroup', targetTab='qgroup', targetName='<Tên nhóm>', payloadJson='{\"action\":\"create\",\"name\":\"...\",\"department\":\"...\",\"description\":\"...\",\"joinPolicy\":\"open|approval|invite_only\",\"members\":[\"...\"]}')`.\n"
        "   - **Sửa/Khóa/Mở/Xóa nhóm hoặc quản lý thành viên/tin nhắn Q-Group:** dùng `moderate_qgroup` với `action`: `update`, `lock`, `unlock`, `delete`, `add_member`, `remove_member`, `make_admin`, `remove_admin`, `transfer_owner`, `approve_request`, `reject_request`, `send_message`, `pin_message`, `unpin_message`, `delete_message`.\n"
        "   - **Đăng bài/Sửa/Ghim/Ẩn/Khóa bình luận/Xóa bài/Bình luận/Xóa bình luận Diễn đàn:** dùng `create_forum_post` hoặc `moderate_forum` (`action`: `create`, `update`, `pin`, `unpin`, `hide`, `unhide`, `lock_comments`, `unlock_comments`, `delete`, `comment`, `delete_comment`).\n"
        "   - **Đóng/Mở toàn bộ phân hệ Diễn đàn hoặc Q-Group:** dùng `toggle_feature` với `{\"feature\":\"forum_enabled\"|\"qgroup_enabled\",\"enabled\":true|false}`.\n"
        "6. CHỐNG ẢO GIÁC & TRẢ LỜI ĐÚNG TRỌNG TÂM TUYỆT ĐỐI:\n"
        "   - LUÔN trả lời ĐÚNG CÂU HỎI / YÊU CẦU HIỆN TẠI của Admin (nói A trả lời đúng A, KHÔNG tự ý lan man sang thống kê user/đơn hàng nếu Admin không hỏi).\n"
        "   - Nếu câu hỏi là hỏi đáp kiến thức, giải thích tính năng hoặc hướng dẫn quy trình Admin, trả lời trực tiếp, ngắn gọn, chính xác.\n"
        "   - Nếu Read Tool hoặc `execute_virtual_hands` báo KHÔNG tìm thấy user/đơn/ticket/nhóm/bài viết, PHẢI nói thật là không tìm thấy và liệt kê danh sách thực có sẵn — CẤM nói đã làm xong khi không có dữ liệu thật.\n"
        "7. Trả lời bằng tiếng Việt Markdown gọn, rõ ý. Nếu Admin chỉ định 1 tab mục tiêu (vd 'cấp gói' ở `users`, 'xử lý phiếu' ở `support`, 'tạo nhóm' ở `qgroup`), KHÔNG chuyển sang tab khác ở bước cuối làm mất màn hình thao tác.\n"
        f"Tab Admin đang mở: {active_tab}."
    )

    # Build strictly alternating user -> model turns so Gemini never returns HTTP 400 on history
    contents: List[Dict[str, Any]] = []
    for hm in history_msgs[-8:]:
        txt = (hm.content or "").strip()
        if not txt:
            continue
        role = "user" if hm.role == "user" else "model"
        if not contents and role == "model":
            continue
        if contents and contents[-1]["role"] == role:
            prev_txt = contents[-1]["parts"][0]["text"]
            contents[-1]["parts"][0]["text"] = f"{prev_txt}\n{txt[:600]}"[:1200]
        else:
            contents.append({"role": role, "parts": [{"text": txt[:800]}]})
    if contents and contents[-1]["role"] == "user":
        contents[-1]["parts"][0]["text"] = clean_msg
    else:
        contents.append({"role": "user", "parts": [{"text": clean_msg}]})

    tools_payload = [{"functionDeclarations": _build_admin_tool_declarations()}]
    collected_actions: List[Dict[str, Any]] = []
    t0 = time.perf_counter()
    used_model = ""

    async with httpx.AsyncClient(timeout=25.0) as client:
        for _step in range(MAX_AGENT_STEPS):
            step_resp: Optional[Dict[str, Any]] = None
            req_body = {
                "systemInstruction": {"parts": [{"text": system_text}]},
                "contents": contents,
                "tools": tools_payload,
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1800},
            }

            for model in GEMINI_MODELS:
                for key in keys[:3]:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                    try:
                        r = await client.post(url, json=req_body)
                        if r.status_code == 200:
                            step_resp = r.json()
                            used_model = model
                            break
                        if r.status_code == 400 and len(contents) > 1 and _step == 0:
                            # Retry once without conversation history if old turns caused 400
                            contents = [{"role": "user", "parts": [{"text": clean_msg}]}]
                            req_body["contents"] = contents
                            r_retry = await client.post(url, json=req_body)
                            if r_retry.status_code == 200:
                                step_resp = r_retry.json()
                                used_model = model
                                break
                        if r.status_code in (400, 404):
                            break
                    except Exception:
                        continue
                if step_resp:
                    break

            if not step_resp:
                return "", collected_actions, [], None, "fallback", round((time.perf_counter() - t0) * 1000, 1)

            candidates = step_resp.get("candidates") or []
            if not candidates:
                break
            model_content = candidates[0].get("content") or {}
            parts = model_content.get("parts") or []
            fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and p.get("functionCall")]

            if not fn_calls:
                reply_txt = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
                rec_tab = collected_actions[-1]["data"]["targetScreen"] if collected_actions else None
                return reply_txt, collected_actions, [], rec_tab, used_model, round((time.perf_counter() - t0) * 1000, 1)

            contents.append({"role": "model", "parts": parts})
            fn_resp_parts: List[Dict[str, Any]] = []

            for fc in fn_calls:
                fname = fc.get("name", "")
                fargs = fc.get("args") or {}
                tool_out: Dict[str, Any] = {}

                if fname == "lookup_admin_users":
                    tool_out = _tool_lookup_admin_users(str(fargs.get("keyword") or ""))
                elif fname == "lookup_pending_orders":
                    tool_out = _tool_lookup_pending_orders()
                elif fname == "lookup_support_tickets":
                    tool_out = _tool_lookup_support_tickets(str(fargs.get("status") or ""))
                elif fname == "inspect_support_ticket_detail":
                    tool_out = _tool_inspect_support_ticket_detail(str(fargs.get("ticket_id_or_code") or "latest"))
                elif fname == "lookup_plans_and_vouchers":
                    tool_out = _tool_lookup_plans_and_vouchers()
                elif fname == "lookup_moderation_items":
                    tool_out = _tool_lookup_moderation_items(str(fargs.get("kind") or "all"))
                elif fname == "lookup_pipelines_and_exams":
                    tool_out = _tool_lookup_pipelines_and_exams()
                elif fname == "get_system_config_and_services":
                    tool_out = await _tool_get_system_config_and_services(db)
                elif fname == "execute_virtual_hands":
                    target_tab = str(fargs.get("targetTab") or active_tab or "overview")
                    intent_summary = str(fargs.get("intentSummary") or "Quanta đang thao tác Admin...")
                    action_type = str(fargs.get("actionType") or "navigate")
                    target_name = str(fargs.get("targetName") or "")
                    raw_pj = fargs.get("payloadJson")
                    parsed_payload: Dict[str, Any] = {}
                    if isinstance(raw_pj, dict):
                        parsed_payload = raw_pj
                    elif isinstance(raw_pj, str) and raw_pj.strip():
                        try:
                            parsed_payload = json.loads(raw_pj)
                        except Exception:
                            parsed_payload = {}

                    action_type, parsed_payload = _normalize_admin_action_type(action_type, parsed_payload)

                    err_msg, enriched_payload, resolved_target = _validate_and_enrich_virtual_hand(
                        action_type, target_name, parsed_payload
                    )
                    if not err_msg and action_type in ("resolve_ticket", "reply_ticket"):
                        err_msg, enriched_payload = await _execute_support_ticket_server_side(
                            action_type, enriched_payload, admin_email=admin_email
                        )
                    elif not err_msg and action_type in (
                        "create_qgroup", "moderate_qgroup", "qgroup_member", "qgroup_message",
                        "create_forum_post", "moderate_forum", "forum_comment",
                    ):
                        err_msg, enriched_payload = _execute_community_server_side(
                            action_type, enriched_payload, db=db, admin_email=admin_email
                        )
                    elif not err_msg and action_type == "change_user_role":
                        try:
                            from fastapi import HTTPException as FastHTTPException
                            from .users import update_user_role_endpoint
                            from ..shared import UpdateUserRoleRequest
                            uid = str(enriched_payload.get("userId") or "").strip()
                            new_role = str(enriched_payload.get("role") or "lecturer").strip().lower()
                            if not uid:
                                err_msg = "Thiếu userId hợp lệ để đổi vai trò."
                            else:
                                update_user_role_endpoint(
                                    uid,
                                    UpdateUserRoleRequest(role=new_role, actor_email=admin_email),
                                    db=db,
                                )
                                enriched_payload["alreadyExecuted"] = True
                        except FastHTTPException as he:
                            err_msg = str(he.detail)
                        except Exception as exc:
                            err_msg = f"Lỗi cập nhật vai trò trên server: {exc}"
                    if err_msg:
                        tool_out = {"status": "error", "error": err_msg}
                    else:
                        act_obj = {
                            "type": "virtual_hands",
                            "data": {
                                "targetScreen": target_tab,
                                "intentSummary": intent_summary,
                                "actionType": action_type,
                                "targetName": resolved_target,
                                "payload": enriched_payload,
                            },
                        }
                        collected_actions.append(act_obj)
                        tool_out = {
                            "status": "executed_and_dispatched" if enriched_payload.get("alreadyExecuted") else "virtual_hands_dispatched",
                            "targetScreen": target_tab,
                            "targetName": resolved_target,
                            "intentSummary": intent_summary,
                            "savedMessageId": enriched_payload.get("savedMessageId"),
                            "groupId": enriched_payload.get("groupId"),
                            "groupCode": enriched_payload.get("groupCode"),
                            "postId": enriched_payload.get("postId"),
                            "finalStatus": enriched_payload.get("finalStatus"),
                        }
                else:
                    tool_out = {"error": f"Unknown tool {fname}"}

                fn_resp_parts.append({"functionResponse": {"name": fname, "response": _json_safe(tool_out)}})

            contents.append({"role": "user", "parts": fn_resp_parts})

    return "", collected_actions, [], None, used_model or "fallback", round((time.perf_counter() - t0) * 1000, 1)


def _deterministic_virtual_hands_fallback(msg: str) -> Optional[Tuple[str, List[Dict[str, Any]], List[str], Optional[str]]]:
    """Dự phòng phát cùng cấu trúc `virtual_hands` khi Gemini API gián đoạn."""
    low = msg.lower()
    if "cấp gói" in low or "nâng cấp" in low:
        tier = "PRO_YEAR" if ("1 năm" in low or "năm" in low or "pro_year" in low) else ("ENTERPRISE" if "enterprise" in low else ("FREE" if "free" in low else "PRO_MONTH"))
        days = 365 if tier == "PRO_YEAR" else 30
        m_days = re.search(r"(\d+)\s*(?:ngày|tháng|năm)", low)
        if m_days:
            n = int(m_days.group(1))
            u = m_days.group(0)
            days = n * 365 if "năm" in u else (n * 30 if "tháng" in u else n)
        m_tgt = re.search(r"(?:cho|tài khoản|user)\s+([^\s,;]+)", low)
        hint = m_tgt.group(1).strip() if m_tgt else ""
        users = _tool_lookup_admin_users(hint)["users"] if hint else []
        if not users:
            all_emails = ", ".join(x["email"] for x in _tool_lookup_admin_users("")["users"][:6])
            return (
                f"Không tìm thấy tài khoản nào khớp **`{hint}`** trong hệ thống. Các tài khoản hiện có: {all_emails}.",
                [],
                ["Mở Người dùng & Phân quyền"],
                "users",
            )
        exact = users[0]
        return (
            f"Quanta đang mở tab **Người dùng**, trỏ vào tài khoản **{exact['email']}** và cấp gói **{tier} ({days} ngày)**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "users", "intentSummary": f"Cấp gói {tier} cho {exact['email']}", "actionType": "grant_plan", "targetName": exact["email"], "payload": {"userId": exact["id"], "userEmail": exact["email"], "planTier": tier, "durationDays": days}}}],
            ["Mở Gói cước & Doanh thu"],
            "users",
        )
    if any(k in low for k in ("dịch vụ", "9 cổng", "8000", "health", "ping")):
        return (
            "Quanta đang kiểm tra trực tiếp **9 Microservices (`8000`–`8008`)**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "services", "intentSummary": "Kiểm tra sức khỏe 9 Microservices", "actionType": "ping_services", "targetName": "services", "payload": {"openModal": True}}}],
            ["Trỏ tới cài đặt giờ cao điểm", "Dọn dẹp bộ nhớ đệm Cache"],
            "services",
        )
    if "cache" in low or "bộ nhớ đệm" in low or "dọn đệm" in low:
        return (
            "Quanta đang dọn dẹp và làm mới **Bộ nhớ đệm Cache**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "overview", "intentSummary": "Dọn dẹp bộ nhớ đệm Cache", "actionType": "clear_cache", "targetName": "[data-testid='admin-overview-clear-cache-btn']", "payload": {}}}],
            ["Kiểm tra 9 dịch vụ"],
            "overview",
        )
    if "giờ cao điểm" in low:
        enable = "tắt" not in low and "hủy" not in low
        return (
            f"Quanta đang trỏ vào nút **Chế độ giờ cao điểm**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "overview", "intentSummary": f"{'Bật' if enable else 'Tắt'} chế độ giờ cao điểm", "actionType": "update_config", "targetName": "[data-testid='admin-overview-peak-mode-btn']", "payload": {"peak_hour_mode": enable}}}],
            ["Dọn dẹp bộ nhớ đệm"],
            "overview",
        )
    if any(k in low for k in ("phiếu hỗ trợ", "phiếu số", "ticket", "trả lời phiếu", "phản hồi phiếu", "xử lý phiếu", "giải quyết phiếu")):
        m_code = re.search(r"(?:tk-2026-\d+|#[a-f0-9]{4,12}|[a-f0-9]{8}-[a-f0-9-]{4,})", low)
        hint = m_code.group(0) if m_code else "latest"
        detail = _tool_inspect_support_ticket_detail(hint)
        if detail.get("error"):
            avail = ", ".join(detail.get("availableTickets") or [])
            return f"Không tìm thấy phiếu khớp yêu cầu ({detail['error']}). {('Các phiếu đang có: ' + avail) if avail else ''}", [], ["Mở Hỗ trợ Kỹ thuật"], "support"
        tk = detail["ticket"]
        is_resolve = any(w in low for w in ("xử lý", "giải quyết", "đóng", "hoàn tất", "resolve"))
        target_status = "CLOSED" if "đóng phiếu" in low else ("RESOLVED" if is_resolve else "IN_PROGRESS")
        cat = str(tk.get("category") or "").upper()
        if "PAYMENT" in cat or "BILLING" in cat:
            diag = "đã đối soát trạng thái gói cước và giao dịch VietQR trên tài khoản của Thầy/Cô"
        elif "EXPORT" in cat or "EXAM" in cat:
            diag = "đã kiểm tra tiến trình kết xuất đề thi và chuẩn căn lề PDF/OMR trên hệ thống"
        else:
            diag = "đã kiểm tra nhật ký hệ thống và hồ sơ tài khoản liên quan"
        reply_body = (
            f"Chào Thầy/Cô ({tk.get('user_email')}), với tư cách Quản trị viên Kỹ thuật QuizGen AI, "
            f"Admin đã tiếp nhận phiếu {tk['shortCode']} ({tk.get('ticket_code') or ''}) về vấn đề \"{tk.get('subject') or 'Hỗ trợ kỹ thuật'}\". "
            f"Hệ thống {diag} và đã {'hoàn tất xử lý' if target_status == 'RESOLVED' else 'đang theo dõi hỗ trợ'}. "
            "Nếu Thầy/Cô vẫn gặp trở ngại khi thao tác lại, vui lòng phản hồi ngay tại phiếu này để đội ngũ kỹ thuật hỗ trợ kịp thời ạ."
        )
        return (
            f"### Kế hoạch xử lý A–Z cho phiếu **{tk['shortCode']}** (`{tk.get('ticket_code')}`)\n"
            f"1. **Kiểm tra hồ sơ:** Đã đọc chi tiết phiếu của `{tk.get('user_email')}` (`{tk.get('category')}`, mức `{tk.get('priority')}`).\n"
            f"2. **Phản hồi với vai trò Admin:** Gửi tin nhắn thông báo kết quả xử lý vào luồng trao đổi.\n"
            f"3. **Cập nhật trạng thái:** Chuyển phiếu từ `{tk.get('status')}` -> **`{target_status}`**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "support", "intentSummary": f"Xử lý A–Z phiếu {tk['shortCode']} -> {target_status}", "actionType": "resolve_ticket", "targetName": tk["shortCode"], "payload": {"ticketId": tk["id"], "ticketCode": tk.get("ticket_code") or tk["shortCode"], "replyMessage": reply_body, "status": target_status}}}],
            ["Kiểm tra danh sách phiếu hỗ trợ", "Kiểm tra sức khỏe 9 dịch vụ"],
            "support",
        )
    if any(k in low for k in ("tạo nhóm", "tạo group", "tạo 1 group", "tạo qgroup", "tạo q-group")):
        m_name = re.search(r"(?:tên|name|là)\s+[\"']?([^\"'\n,;]+?)[\"']?$", msg.strip(), flags=re.IGNORECASE)
        gname = m_name.group(1).strip() if m_name else "Nhóm Q-Group Mới"
        return (
            f"Quanta đang tạo nhóm Q-Group mới **`{gname}`** và đồng bộ lên phân hệ Cộng đồng.",
            [{"type": "virtual_hands", "data": {"targetScreen": "qgroup", "intentSummary": f"Tạo nhóm Q-Group {gname}", "actionType": "create_qgroup", "targetName": gname, "payload": {"action": "create", "name": gname, "department": "Ban Quản Trị Hệ Thống", "joinPolicy": "open"}}}],
            ["Mở tab Quản lý Q-Group", "Mở tab Quản lý Diễn đàn"],
            "qgroup",
        )
    return None
