# -*- coding: utf-8 -*-
"""
Quanta Copilot Agentic ReAct Loop (Native Function Calling):
- Thay thế prompt khổng lồ + regex parsing bằng vòng lặp ReAct Tool-Use thực thụ.
- Tự động gọi Read Tools (tìm sách, đọc trang, RAG, ngân hàng câu hỏi, gói cước, ticket).
- Self-correction khi tool trả về lỗi.
- Write/Action Tools mặc định trả về Thẻ Tương Tác có Safe Action Gating.
"""

import asyncio
from datetime import datetime
import hashlib
import json
import re
import threading
import time
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import google.generativeai as genai

_GENAI_CONFIG_LOCK = threading.Lock()

try:
    from .copilot_tools import TOOL_STATUS_LABELS, get_copilot_tool_declarations
    from .copilot_tool_executor import apply_safe_action_gating, execute_copilot_tool
    from .copilot_context_broker import build_proactive_ui_context
    from .copilot_router import DOMAINS, route_intent
    from .copilot_system_rag import format_current_user_identity_line
    from .vn_lunar_calendar import get_vietnam_calendar_summary
    from .generator import get_genai_client_for_key, key_fingerprint, MAX_KEY_PROBES_PER_MODEL
except ImportError:
    from src.copilot_tools import TOOL_STATUS_LABELS, get_copilot_tool_declarations
    from src.copilot_tool_executor import apply_safe_action_gating, execute_copilot_tool
    from src.copilot_context_broker import build_proactive_ui_context
    from src.copilot_router import DOMAINS, route_intent
    from src.copilot_system_rag import format_current_user_identity_line
    from src.vn_lunar_calendar import get_vietnam_calendar_summary
    from src.generator import get_genai_client_for_key, key_fingerprint, MAX_KEY_PROBES_PER_MODEL

MAX_AGENT_STEPS = 10


def _format_user_display_name(user_title: Any, user_name: Any) -> str:
    clean_name = re.sub(r"\s+", " ", str(user_name or "")).strip() or "anh/chị"
    clean_title = re.sub(r"\.+$", "", re.sub(r"\s+", " ", str(user_title or "")).strip())
    if not clean_title:
        return re.sub(r"^(ThS|TS|GS|PGS)\.{2,}\s*", r"\1. ", clean_name, flags=re.IGNORECASE)
    normalized_name = re.sub(r"^(ThS|TS|GS|PGS)\.{2,}\s*", r"\1. ", clean_name, flags=re.IGNORECASE)
    if re.match(rf"^{re.escape(clean_title)}\.?(?:\s+|$)", normalized_name, re.IGNORECASE):
        return normalized_name
    return f"{clean_title}. {normalized_name}"


_DOMAIN_SKILL_PROMPTS: Dict[str, str] = {
    "docs_generate": (
        "[KỸ NĂNG MIỀN: GIÁO TRÌNH & SINH ĐỀ BƯỚC 1–2]\n"
        "- Thư viện Giáo trình ('mở xem giáo trình...', 'xem trang 10 sách...', 'xóa tài liệu...'): BẮT BUỘC gọi `list_documents` trước để lấy đúng `documentId` và `documentName`, sau đó gọi `execute_virtual_hands(actionType='open_document_preview'|'delete_document', targetScreen='upload', payload={'documentId': '...', 'documentName': '...', 'pageNumber': ...})`.\n"
        "- Khi người dùng yêu cầu sinh câu hỏi / tạo đề trên web hoặc chạy 4 bước ('sinh đề', 'tạo đề', 'chạy full 4 bước'...): BẮT BUỘC điều khiển `execute_virtual_hands(actionType='exam_generation', targetScreen='generate', payload={'bookName': '...', 'chapterTitle': '...', 'questionCount': ..., 'bloomRatio': '...', 'pedagogicalPrompt': '...'})` đi qua màn hình thật thay vì dùng `propose_exam_blueprint` (chỉ dùng `propose_exam_blueprint` khi chỉ xin xem ma trận tham khảo trong chat). Nếu chưa rõ sách/chương/số câu/tỉ lệ Bloom, hãy trao đổi hỏi chốt trước trừ khi được bảo tự chọn giúp. Khi đã chốt đủ full 4 bước: ghép chuỗi `navigate('upload')` -> `exam_generation` -> `wait_for(waitScreen='review')` -> `review_workspace_action(approve_all)` -> `review_workspace_action(proceed_to_bank)` -> `manage_question_bank(bankAction='export', format='docx'|'pdf')`."
    ),
    "review_bank_export": (
        "[KỸ NĂNG MIỀN: DUYỆT ĐỀ, NGÂN HÀNG ĐỀ & XUẤT FILE BƯỚC 3–4]\n"
        "- Duyệt câu hỏi Bước 3 (`review`): gọi `execute_virtual_hands(actionType='review_workspace_action', targetScreen='review', payload={'reviewAction': 'approve'|'reject'|'approve_all'|'select_question'|'proceed_to_bank', 'questionId': '...', 'questionIndex': ..., 'note': '...'})`.\n"
        "- Ngân hàng Đề Bước 4 (`bank`): gọi `list_saved_exams` hoặc `inspect_saved_exam` trước khi mở/xuất/xóa bằng `execute_virtual_hands(actionType='manage_question_bank', targetScreen='bank', payload={'bankAction': 'view'|'export'|'delete'|'filter', 'examId': '...', 'examTitle': '...', 'format': 'docx'|'pdf'|'bundle', 'keyword': '...'})`.\n"
        "- Xuất Word/PDF/Gói khảo thí: ưu tiên `execute_virtual_hands(manage_question_bank: export)` hoặc `export_questions_docx(title=..., format=..., useWorkspace=True)` khi đang có câu hỏi phiên UI (`totalQuestions > 0`). TUYỆT ĐỐI KHÔNG tự bịa đường dẫn `/api/v1/ai/chat/exports/...` nếu tool `export_questions_docx` không trả `downloadUrl`, và Quanta KHÔNG gửi Email đính kèm đề thi."
    ),
    "qgroup_forum": (
        "[KỸ NĂNG MIỀN: HỘI NHÓM Q-GROUP & DIỄN ĐÀN HỌC THUẬT]\n"
        "- Hủy kết bạn / Gọi Huddle / Ghi âm voice / Nhắn tin / Rời nhóm: Nếu chưa có `targetId`/`targetEmail` duy nhất trong danh bạ, BẮT BUỘC gọi `lookup_qgroup_contacts(query=...)` trước! Nếu >= 2 người trùng tên, DỪNG LẠI hỏi rõ họ tên & email trước khi gọi `execute_virtual_hands`. Nếu người dùng bảo mở/gửi tới 'bạn bè gần nhất', dùng ngay người tương tác gần nhất trong danh bạ.\n"
        "- Nhắn 1-1/nhóm: `execute_virtual_hands(actionType='send_qgroup_message', targetScreen='qgroup', payload={'targetId': '...', 'targetEmail': '...', 'targetName': '...', 'message': '...'})`. Nhắn TẤT CẢ mọi người/nhóm: gọi 1 lệnh `execute_virtual_hands(actionType='broadcast_qgroup_message', targetScreen='qgroup', payload={'scope': 'all'|'all_friends'|'all_groups', 'message': '...'})`.\n"
        "- Gửi file đề qua chat: `execute_virtual_hands(actionType='send_qgroup_exam', targetScreen='qgroup', payload={'targetId': '...', 'examId': '...', 'format': 'docx'|'pdf', 'message': '...'})`.\n"
        "- Thu hồi / Xóa tin nhắn hoặc tệp vừa gửi trong Q-Group: TUYỆT ĐỐI CẤM gọi `send_qgroup_message` để tự gửi tin nhắn 'xin phép đính chính / thu hồi' giả vờ đã xóa file! Phải báo đúng thực tế hoặc hướng dẫn người dùng bấm biểu tượng Thu hồi tin nhắn (mũi tên hoàn tác) ngay trên tin nhắn trong Q-Group.\n"
        "- Gọi Huddle (`call_huddle`) vs Ghi âm tin nhắn thoại (`record_voice` bấm `qgroup-composer-record-btn`), Lời mời kết bạn (`list_friend_requests`, `send_friend_request`, `respond_friend_request`), Tạo/rời nhóm (`create_qgroup`, `leave_group`), Tìm giảng viên toàn hệ thống (`search_system_lecturers`).\n"
        "- Diễn đàn (`forum`): Gọi `list_forum_posts(query=...)` trước khi sửa/xóa/tim/chia sẻ; phân biệt `post_forum` (đăng mới) vs `edit_post(mode='append')` (sửa bài cũ) vs `like_comment_post` vs `delete_forum_comment(postId=..., commentId=...)` vs `share_post` vs `delete_post`."
    ),
    "billing_support": (
        "[KỸ NĂNG MIỀN: GÓI CƯỚC, HỒ SƠ BẢO MẬT & TRUNG TÂM HỖ TRỢ]\n"
        "- Phân biệt rõ: hỏi gói cước/hạn mức/token còn lại -> gọi `get_user_plan_and_quota()`; hỏi phiếu hỗ trợ -> gọi `get_my_support_tickets()`.\n"
        "- Hễ người dùng muốn gửi hỗ trợ hoặc mô tả sự cố (dù ngắn) -> GỌI NGAY `prepare_support_ticket(autoSubmit=false)` để dựng sẵn Thẻ Phiếu Hỗ Trợ; không hẹn suông.\n"
        "- Mở Bảng giá: `execute_virtual_hands(actionType='open_pricing', targetScreen=screen, payload={'planCode': 'PRO_YEAR'|'PRO_MONTH'|''})`. Lịch sử thanh toán: `open_billing`. Tab hỗ trợ: `open_support_tab(tab='faq'|'my_tickets'|'create_ticket')`. Đổi avatar / đổi mật khẩu / bảo mật: `execute_virtual_hands(actionType='open_profile', targetScreen=screen, payload={'tab': 'security'|'profile'})`."
    ),
    "general_admin": (
        "[KỸ NĂNG MIỀN: TỔNG QUAN HỆ THỐNG, ĐIỀU HƯỚNG & TRÍ NHỚ]\n"
        "- Thống kê hệ thống (số sách/giảng viên/đề thi): gọi ngay `get_platform_metrics()`, KHÔNG kích hoạt Bàn tay ảo.\n"
        "- Thời sự/Thông tư Bộ GD/kiến thức ngoài: gọi `search_web(query=...)` và đính kèm 2–4 link `[Tiêu đề nguồn](url)` ở cuối.\n"
        "- Điều hướng màn hình: `execute_virtual_hands(actionType='navigate', targetScreen=...)`. Bật/tắt hiệu ứng hạt: `execute_virtual_hands(actionType='toggle_particles', targetScreen=screen, payload={'enabled': False|True})`.\n"
        "- Thơ ca/lời chúc: trả lời trực tiếp 0 tool calls. Trí nhớ dài hạn: `save_user_memory`, `forget_user_memory`, `search_chat_history`."
    ),
}


def _build_agent_system_instruction(
    ctx: Dict[str, Any],
    academic_memory: Optional[Dict[str, Any]] = None,
    user_message: str = "",
    history: Optional[List[Dict[str, Any]]] = None,
    route_info: Optional[Dict[str, Any]] = None,
) -> str:
    screen = ctx.get("currentScreen", "dashboard")
    screen_label = ctx.get("screenLabel", "Không gian làm việc")
    user_name = ctx.get("userName", "anh/chị")
    user_title = ctx.get("academicTitle") or ""
    display_user = _format_user_display_name(user_title, user_name)
    doc_id = ctx.get("documentId") or ctx.get("document_id") or ""
    doc_name = ctx.get("documentName") or ctx.get("document_name") or ""
    active_question = ctx.get("activeQuestion")

    is_remote = ctx.get("isRemoteCommander") or ctx.get("isAntigravityRemote") or screen == "admin_secret_command_center"
    if is_remote:
        return (
            f"Bạn là Antigravity — Trợ lý AI Full-stack đang trực tiếp làm việc trong workspace D:\\HKDN\\Quizgen AI của anh {display_user}. "
            "Xưng 'em', gọi người dùng là 'anh'. Trả lời ngắn gọn, sắc sảo, chính xác kỹ thuật."
        )

    effective_route = route_info if route_info is not None else (
        route_intent(user_message, current_screen=screen, history=history)
        if user_message
        else {"domains": list(DOMAINS), "allowed_screens": None}
    )
    active_domains = [d for d in (effective_route.get("domains") or list(DOMAINS)) if d in _DOMAIN_SKILL_PROMPTS]
    if not active_domains:
        active_domains = list(DOMAINS)
    raw_screens = effective_route.get("allowed_screens")
    allowed_screens = set(raw_screens) if raw_screens else None

    mem = academic_memory or {}
    subjects = mem.get("subject_areas") or []
    bloom_pref = mem.get("preferred_bloom_ratio")
    pref_difficulty = mem.get("preferred_difficulty") or ""
    ped_style = mem.get("pedagogical_style") or ""
    custom_notes = mem.get("custom_notes") or []
    conv_summary = re.sub(r"\s*\[\[\s*FOLLOWUPS\s*:.*?\]\]\s*", "", str(mem.get("conversation_summary") or ""), flags=re.IGNORECASE | re.DOTALL).strip()

    try:
        now_vn = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    except Exception:
        now_vn = datetime.now()
    vn_time_str = f"{now_vn.hour:02d}:{now_vn.minute:02d}:{now_vn.second:02d} ngày {now_vn.day:02d}/{now_vn.month:02d}/{now_vn.year} (Giờ Việt Nam GMT+7)"
    vn_cal = get_vietnam_calendar_summary(now_vn)

    lines = [
        "Bạn là Quanta — Quản gia Khảo thí Học thuật & Trợ lý Điều hành AI (Agentic Copilot) của nền tảng QuizGen AI.",
        format_current_user_identity_line(ctx, display_user, screen_label, screen),
        (
            f"THỜI GIAN & LỊCH ÂM DƯƠNG VIỆT NAM (GMT+7): Hiện tại là {vn_time_str}, "
            f"tức {vn_cal['lunarText']}. Mùng 1 Tết Nguyên Đán sắp tới ({vn_cal['nextTetYearCanChi']}) "
            f"là ngày {vn_cal['nextTetSolar']} (còn {vn_cal['daysToNextTet']} ngày nữa)."
        ),
        "",
        "NGUYÊN TẮC CỐT LÕI:",
        "1. Xưng 'Quanta' hoặc 'em', gọi người dùng lịch sự ('Thầy/Cô' hoặc 'anh/chị' tự nhiên). Khi nhắc email tài khoản hiện tại, BẮT BUỘC dùng đúng `Email tài khoản đang đăng nhập` nêu ở trên — không lấy nhầm email bạn bè Q-Group.",
        "2. Giao tiếp thông thường (chào hỏi, cảm ơn, hỏi thăm): trả lời gọn, KHÔNG gọi tool thừa.",
        "3. Mọi dữ liệu thực tế (sách, chương, câu hỏi, đề thi, gói cước, ticket, bạn bè, lời mời, tin nhắn, diễn đàn) PHẢI đọc qua Read Tools tương ứng. Không bịa số liệu, ID, hoặc link tải.",
        "4. Nếu tool báo lỗi/thiếu ID, đọc `hint` và tự gọi Read Tool bổ sung để sửa. Lỗi tiền kiểm (`*_NOT_FOUND`, `MODULE_IN_MAINTENANCE`...) hoặc dữ liệu rỗng phải BÁO THẲNG SỰ THẬT và dám đính chính lịch sự khi người dùng nhớ nhầm.",
        "5. LUẬT TẬP ĐÓNG & BẢO MẬT (CLOSED-WORLD WHITELIST): Chỉ khẳng định màn hình/tab/nút/tính năng có mặt trong `Zone Passport` (`search_system_knowledge`), `Bản đồ UI` (`lookup_ui_addresses`) hoặc `docs/`. Khi người dùng hỏi cách dùng tính năng, quy trình hoặc nút bấm ở đâu ('làm sao...', 'cách...', 'nút ... ở đâu'), BẮT BUỘC gọi `search_system_knowledge(query, screen)` hoặc `lookup_ui_addresses(query, screen)` để đối chiếu địa chỉ thật trước khi trả lời. Không tìm/tiết lộ `password_hash`, API key; hỏi xác nhận trước thao tác xóa/rời nhóm rủi ro cao; công thức Toán/Lý/Hóa viết LaTeX (`$...$` / `$$...$$`); CSKH chính thức: Hotline/Zalo `0364591363`, `quizgen.ai.team@gmail.com`.",
        "6. BẢO VỆ LẬP TRƯỜNG HỌC THUẬT: Khi bị chất vấn chuyên đề ('sao lại ra...', 'đây là... mà'), không xin lỗi suông hay tạo lại ma trận cũ; phân tích thẳng bản chất chuyên môn và đề xuất sách/chương phù hợp.",
        "7. BÀN TAY ẢO & THỰC THI ĐA BƯỚC (`execute_virtual_hands`): Khi thao tác giao diện nhiều bước nối tiếp, phát đủ toàn bộ `execute_virtual_hands` theo thứ tự (nhấn/gõ/chọn phần tử lẻ qua `lookup_ui_addresses(query, screen)` -> `click`/`type`/`set_value`/`select_item`/`wait_for`). Không chép tên biến/zone nội bộ (`profile.modal`, `patch_question`...) ra câu trả lời. Khi thức giấc từ `[QUANTA_INCIDENT_RECOVERY]`, kiểm tra nguyên nhân thật để sửa tiếp hoặc giải thích trung thực.",
        "8. CUỐI CÂU TRẢ LỜI LUÔN KÈM DÒNG ẨN GỢI Ý (< 45 ký tự/gợi ý): `[[FOLLOWUPS: \"Gợi ý 1\" | \"Gợi ý 2\"]]` (không giải thích thẻ này).",
        "",
    ]

    for dom in active_domains:
        lines.append(_DOMAIN_SKILL_PROMPTS[dom])

    ui_snap = ctx.get("uiSnapshot") or {}
    snap_glob = ui_snap.get("global") if isinstance(ui_snap, dict) else {}
    snap_s1 = ui_snap.get("step1_upload") if isinstance(ui_snap, dict) else {}
    snap_s2 = ui_snap.get("step2_generate") if isinstance(ui_snap, dict) else {}
    snap_s3 = ui_snap.get("step3_review") if isinstance(ui_snap, dict) else {}
    snap_s4 = ui_snap.get("step4_bank") if isinstance(ui_snap, dict) else {}

    s2_book = (snap_s2 or {}).get("selectedBook") if isinstance(snap_s2, dict) else None
    s1_book = ((snap_s1 or {}).get("previewDocument") or (snap_s1 or {}).get("selectedBook")) if isinstance(snap_s1, dict) else None
    effective_doc_id = (
        (snap_glob or {}).get("activeBookId")
        or (s2_book if isinstance(s2_book, str) and s2_book.strip() else (s2_book.get("id") if isinstance(s2_book, dict) else None))
        or (s1_book.get("id") if isinstance(s1_book, dict) else None)
        or doc_id
    )
    effective_doc_name = (
        (snap_glob or {}).get("activeBookName")
        or ((snap_s2 or {}).get("selectedBookName") if isinstance(snap_s2, dict) else None)
        or (s2_book.get("name") if isinstance(s2_book, dict) else None)
        or (s1_book.get("name") if isinstance(s1_book, dict) else None)
        or doc_name
    )
    total_qs_on_ui = (snap_glob or {}).get("totalQuestions")

    if effective_doc_id and not (ctx.get("documentId") or ctx.get("document_id")):
        ctx["documentId"] = effective_doc_id
    if effective_doc_name and not (ctx.get("documentName") or ctx.get("document_name")):
        ctx["documentName"] = effective_doc_name

    proactive_context = build_proactive_ui_context(
        user_message,
        ctx,
        history=history,
        allowed_screens=allowed_screens,
    )
    if proactive_context:
        lines.append(f"\nTÌNH BÁO DỮ LIỆU THỰC TẾ HỆ THỐNG (0-TOKEN PREFETCH):\n{proactive_context}")

    if effective_doc_id or effective_doc_name:
        lines.append(f"\nGIÁO TRÌNH ĐANG CHỌN TRÊN UI: '{effective_doc_name}' (ID: {effective_doc_id})")
    ws_qs = ctx.get("workspaceQuestions")
    ws_count = len(ws_qs) if isinstance(ws_qs, list) else total_qs_on_ui
    if isinstance(ws_count, int):
        lines.append(
            f"SỐ CÂU HỎI HIỆN CÓ TRONG PHIÊN UI (BƯỚC 3/4): {ws_count} câu"
            + (" (đã đồng bộ sẵn — khi gọi `export_questions_docx` hãy đặt `useWorkspace=true` để xuất đủ toàn bộ)" if ws_count > 0 else "")
        )
    if isinstance(snap_s1, dict) and snap_s1:
        lines.append(f"TRẠNG THÁI BƯỚC 1 (THƯ VIỆN GIÁO TRÌNH): {json.dumps(snap_s1, ensure_ascii=False)[:350]}")
    if isinstance(snap_s2, dict) and snap_s2:
        lines.append(f"TRẠNG THÁI BƯỚC 2 (SINH CÂU HỎI AI): {json.dumps(snap_s2, ensure_ascii=False)[:350]}")
    if isinstance(snap_s3, dict) and snap_s3:
        lines.append(f"TRẠNG THÁI BƯỚC 3 (DUYỆT CÂU HỎI): {json.dumps(snap_s3, ensure_ascii=False)[:350]}")
    if isinstance(snap_s4, dict) and snap_s4:
        lines.append(f"TRẠNG THÁI BƯỚC 4 (NGÂN HÀNG ĐỀ): {json.dumps(snap_s4, ensure_ascii=False)[:350]}")
    if subjects:
        lines.append(f"BỘ MÔN GẦN ĐÂY: {', '.join(subjects[:6])}")
    if bloom_pref:
        lines.append(f"TỈ LỆ BLOOM ƯA THÍCH: {json.dumps(bloom_pref, ensure_ascii=False)}")
    if pref_difficulty:
        lines.append(f"MỨC ĐỘ KHÓ ƯU TIÊN: {pref_difficulty}")
    if ped_style:
        lines.append(f"PHONG CÁCH SƯ PHẠM: {ped_style}")
    if custom_notes:
        lines.append(f"GHI CHÚ DÀI HẠN CỦA GIẢNG VIÊN: {'; '.join(str(n) for n in custom_notes[-12:])}")
    if conv_summary:
        lines.append(f"\nTÓM TẮT MẠCH HỘI THOẠI TRƯỚC ĐÓ (TRÍ NHỚ CUỐN CHIẾU):\n{conv_summary}")

    if active_question and isinstance(active_question, dict):
        lines.append(
            f"\nCÂU HỎI ĐANG XEM (ID: {active_question.get('id', 'N/A')}): "
            f"{active_question.get('question', '')[:300]} | Đáp án: {active_question.get('correctAnswerId', '')} | Bloom: {active_question.get('bloomLevel', '')}"
        )

    return "\n".join(lines)


def _extract_suggestions(message: str, screen: str) -> List[str]:
    clean_msg = (message or "").lower()
    if any(k in clean_msg for k in ("lỗi", "thanh toán", "nạp", "support", "hỗ trợ", "ticket")):
        return ["📞 Hotline Zalo 0364591363", "💳 Kiểm tra gói cước & hạn mức", "🎫 Xem ticket hỗ trợ của tôi"]
    if screen == "generate":
        return ["📊 Đề xuất ma trận Bloom 20 câu", "📖 Tóm tắt các chương giáo trình", "⚡ Sinh 5 câu hỏi mẫu"]
    if screen == "bank":
        return ["📄 Xuất đề thi Word (.docx)", "🔍 Tìm câu hỏi Vận dụng cao", "📋 Xem các đề thi đã lưu"]
    return ["📚 Liệt kê giáo trình hiện có", "⚡ Đề xuất ma trận đề thi", "💡 Giải thích câu hỏi này"]


def _proto_to_python(val: Any) -> Any:
    """Chuyển đệ quy protobuf MapComposite/RepeatedComposite thành dict/list Python thuần."""
    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if hasattr(val, "items") and callable(val.items):
        return {str(k): _proto_to_python(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)) or hasattr(val, "__iter__"):
        return [_proto_to_python(item) for item in val]
    return val


def _sanitize_for_proto(val: Any) -> Any:
    """Chuyển đệ quy datetime/Decimal/UUID/bytes thành primitive JSON an toàn cho Protobuf Struct."""
    from datetime import date, datetime
    from decimal import Decimal
    from uuid import UUID

    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return int(val) if val == val.to_integral_value() else float(val)
    if isinstance(val, UUID):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return bytes(val).decode("utf-8", errors="replace")
    if isinstance(val, dict):
        return {str(k): _sanitize_for_proto(v) for k, v in val.items()}
    if isinstance(val, (list, tuple, set)):
        return [_sanitize_for_proto(item) for item in val]
    return str(val)


def _extract_function_calls(response: Any) -> List[Any]:
    calls: List[Any] = []
    try:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return calls
        parts = getattr(candidates[0].content, "parts", None) or []
        for p in parts:
            fc = getattr(p, "function_call", None)
            if fc and getattr(fc, "name", None):
                calls.append(fc)
    except Exception:
        pass
    return calls


def _extract_text(response: Any) -> str:
    try:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return getattr(response, "text", "") or ""
        parts = getattr(candidates[0].content, "parts", None) or []
        texts = [getattr(p, "text", "") for p in parts if getattr(p, "text", None)]
        return "\n".join(texts).strip()
    except Exception:
        try:
            return (response.text or "").strip()
        except Exception:
            return ""


def verify_and_sanitize_reply(
    reply: str,
    actions: List[Dict[str, Any]],
    user_message: str,
) -> str:
    """
    Trụ cột 4 - Deterministic Verifier:
    Bộ lọc code cứng chặn họng 100% ảo giác về xuất file Word/PDF/Zip, link tải giả, raw JSON action dump,
    hứa hẹn gửi email trái phép, hoặc rò rỉ vết suy nghĩ nội tâm (CoT) / mã lỗi debug từ tool runner.
    """
    clean_reply = reply.strip() if reply else ""
    valid_export_urls = {
        str((a.get("data") or {}).get("downloadUrl") or "").strip()
        for a in actions
        if isinstance(a, dict) and a.get("type") == "export_docx" and (a.get("data") or {}).get("downloadUrl")
    }
    has_export_action = bool(valid_export_urls)
    has_ui_or_nav_action = any(isinstance(a, dict) and a.get("type") in ("virtual_hands", "navigate") for a in actions)

    # 0. Gỡ bỏ các khối ```json ... ``` hoặc ```action:...``` rò rỉ action payload ra văn bản chat
    raw_json_action_block_re = re.compile(
        r"```(?:(?:json)?\s*[\[\{][^`]*?(?:\"?actionType\"?\s*:\s*\"[^\"]+\"|\"?targetScreen\"?\s*:\s*\"[^\"]+\")|action:(?:export_docx|virtual_hands|DISPLAY_METRIC_CARD|metric_card|workflow_live|WORKFLOW_STEP|navigate))[^`]*?```",
        re.IGNORECASE | re.DOTALL,
    )
    if raw_json_action_block_re.search(clean_reply):
        clean_reply = raw_json_action_block_re.sub("", clean_reply).strip()
        if not clean_reply:
            clean_reply = (
                "Dạ hệ thống chưa kích hoạt được Bàn tay ảo cho thao tác vừa rồi nên em không thực hiện ngầm được. "
                "Thầy/Cô vui lòng nhắc lại ngắn gọn yêu cầu để em chạy lại ngay ạ."
            )

    # 0b. Chặn đường link /api/v1/ai/chat/exports/... bịa đặt không khớp với bất kỳ export_docx action thật nào
    found_export_urls = re.findall(r"(?:https?://[^\s\)\]\">']+)?/api/v1/ai/chat/exports/[^\s\)\]\">']+", clean_reply)
    invalid_export_urls = [
        u for u in found_export_urls
        if re.sub(r"^https?://[^/]+", "", u) not in valid_export_urls and u not in valid_export_urls
    ]
    if invalid_export_urls:
        for bad_url in set(invalid_export_urls):
            clean_reply = re.sub(
                rf"(?:📥\s*)?\[[^\]]*\]\(\s*{re.escape(bad_url)}\s*\)",
                "(tải trực tiếp trên thanh công cụ Bước 4)",
                clean_reply,
            )
            clean_reply = clean_reply.replace(bad_url, "")
        clean_reply = re.sub(
            r"Thầy(?:/Cô)?\s+có\s+thể\s+bấm\s+vào\s+liên\s+kết\s+dưới\s+đây[^:\n]*:\s*",
            "File sẽ được tải trực tiếp từ thanh công cụ Bước 4 (Ngân hàng Đề) cho Thầy: ",
            clean_reply,
            flags=re.IGNORECASE,
        ).strip()

    # 1. Phát hiện ảo giác bảo đã xuất file Word / PDF / Bundle trong khi không có action export thật lẫn UI export
    has_ui_bank_export = any(
        isinstance(a, dict)
        and a.get("type") == "virtual_hands"
        and ((a.get("data") or {}).get("actionType") == "manage_question_bank")
        for a in actions
    )
    export_hallucination_patterns = [
        r"(đã|vừa)\s+(xuất|chuẩn bị|tạo)\s+(xong|thành công)?\s*(ra\s+)?(file|tệp)\s*(word|\.docx|pdf|\.pdf|zip|bundle)",
        r"bấm\s+vào\s+(đường\s+)?(link|liên\s*kết|nút)\s*(bên\s+dưới|dưới\s+đây|để\s+tải)",
        r"tải\s+file\s+[\"'].*?\.(docx|pdf|zip)[\"']",
    ]
    claims_export = any(re.search(pat, clean_reply, re.IGNORECASE) for pat in export_hallucination_patterns)
    if claims_export and not has_export_action and not has_ui_bank_export:
        clean_reply = (
            "Dạ, Quanta đã chuẩn bị nội dung câu hỏi hiển thị trên màn hình cho Thầy/Cô rồi ạ. "
            "Hiện tại em chưa tạo được file Word trực tiếp do chưa nhận đủ cấu trúc câu hỏi. "
            "Thầy/Cô vui lòng duyệt các câu hỏi trên trước hoặc cho em biết cần chỉnh sửa gì thêm nhé ạ!"
        )

    # 1b. Đồng bộ số câu hỏi trong lời văn với export_docx thật (tránh lệch số như xuất 2 câu mà ghi '4 câu hỏi')
    if has_export_action:
        first_exp = next(
            (a for a in actions if isinstance(a, dict) and a.get("type") == "export_docx" and (a.get("data") or {}).get("questionCount")),
            None,
        )
        if first_exp:
            real_cnt = int((first_exp.get("data") or {}).get("questionCount") or 0)
            if real_cnt > 0:
                clean_reply = re.sub(
                    r"(chuẩn\s+ma\s+trận\s+)(\d+)(\s+câu\s*hỏi)",
                    lambda m: m.group(0) if int(m.group(2)) == real_cnt else f"{m.group(1)}{real_cnt}{m.group(3)}",
                    clean_reply,
                    flags=re.IGNORECASE,
                )

    # 2. Chỉ chặn ảo giác hứa hẹn gửi FILE / ĐỀ THI qua email (không chặn nhầm nhắn tin / kết bạn Q-Group có nhắc email)
    email_file_hallucination = re.compile(
        r"(?:gửi|chuyển|đính\s+kèm)\s+(?:đề\s+thi|file|tệp|tài\s+liệu|bài\s+thi|word|\.docx|pdf|\.pdf|zip|đáp\s+án)"
        r"[^.\n]{0,80}?(?:qua|tới|đến|về|vào)\s*(?:hòm\s+thư|email|gmail|thư\s+điện\s+tử)",
        re.IGNORECASE,
    )
    if email_file_hallucination.search(clean_reply):
        sentences = [s.strip() for s in re.split(r"(?<=[a-zA-Z0-9_À-ỹ\s])\.(?:\s+|$)|[\r\n]+", clean_reply) if s.strip()]
        filtered = [s for s in sentences if not email_file_hallucination.search(s)]
        clean_reply = ". ".join(filtered)
        if clean_reply and not clean_reply.endswith("."):
            clean_reply += "."
        if not clean_reply or len(clean_reply) < 15:
            clean_reply = "Dạ, hệ thống QuizGen AI hiện tại hỗ trợ tải đề thi trực tiếp trên giao diện web và chưa hỗ trợ gửi tệp qua email cá nhân ạ."

    # 3. Chặn ảo giác bảo đã gửi phiếu hỗ trợ thành công khi autoSubmit=False HOẶC khi chưa có action ticket
    ticket_act = next((a for a in actions if a.get("type") == "support_ticket"), None)
    if ticket_act:
        ticket_data = ticket_act.get("data") or {}
        if not ticket_data.get("autoSubmit"):
            ticket_hallucination_patterns = [
                r"(đã|vừa)\s+(gửi|chuyển|tiếp nhận)\s+(phiếu|ticket|yêu cầu)",
                r"(phiếu|ticket|yêu cầu).*?(đã|vừa)\s+được\s+(gửi|chuyển|tiếp nhận)",
                r"đã\s+gửi\s+(thành công|tới|đến)\s+ban\s+quản\s+trị",
            ]
            claims_sent = any(re.search(pat, clean_reply, re.IGNORECASE) for pat in ticket_hallucination_patterns)
            if claims_sent:
                clean_reply = (
                    "Dạ em đã soạn sẵn phiếu hỗ trợ ở bên dưới. "
                    "Thầy vui lòng kiểm tra nội dung và bấm nút 'Gửi Ticket' để chuyển cho Ban Quản trị nhé ạ!"
                )
    else:
        no_ticket_hallucination_patterns = [
            r"(đã|vừa)\s+(soạn|tạo|chuẩn bị)\s*(?:xong|sẵn)?\s*(?:thẻ\s+)?(?:phiếu|ticket)\s*hỗ\s*trợ",
            r"vui\s+lòng\s+chờ\s+(một\s+chút|giây\s+lát).*?(soạn|tạo)\s*(?:thẻ\s+)?(phiếu|ticket)",
            r"bấm\s+(?:vào\s+)?(?:nút\s+)?[\"']?Gửi\s*Ticket[\"']?",
        ]
        if any(re.search(pat, clean_reply, re.IGNORECASE) for pat in no_ticket_hallucination_patterns):
            clean_reply = (
                "Dạ, hiện tại Thẻ Phiếu Hỗ Trợ vẫn chưa được dựng trên màn hình do thiếu thao tác tạo phiếu từ hệ thống. "
                "Thầy/Cô vui lòng nhắn gọn lại nội dung sự cố (ví dụ: 'lập phiếu hỗ trợ lỗi màn Q-Group lag') để em tạo ngay thẻ phiếu hoặc mở thẳng Trung tâm Hỗ trợ nhé ạ!"
            )

    # 3b. Chặn ảo giác tự nhận đang/đã chạy Bàn tay ảo, chuyển màn hình, gửi tin nhắn, duyệt/xuất... khi không hề có action UI nào
    if not has_ui_or_nav_action and not has_export_action:
        no_ui_hallucination_patterns = [
            r"(đã|vừa)\s+(mở\s*sẵn|chuyển\s*(?:thầy|cô|anh|chị|bạn)?\s*(?:sang|đến|tới)|điều\s+hướng\s+.*?đến)\s+(?:màn\s+hình|trang|diễn\s+đàn|thư\s+viện|hỗ\s+trợ|support|q-?group|bước\s*\d)",
            r"(?:để\s+em|em\s+sẽ|em\s+xin\s+phép)\s+(?:mở|chuyển\s*(?:thầy|cô|anh|chị)?\s*(?:sang|đến|tới)|điều\s+hướng)",
            r"đang\s+(?:điều\s+khiển|cho|kích\s+hoạt)\s+bàn\s+tay\s+ảo",
            r"(đã|vừa)\s+hoàn\s+tất\s+việc\s+(?:gửi|duyệt|chuyển|đăng|xóa|tạo)",
            r"(?:lệnh|tác\s+vụ).*?(?:vừa|đã)\s+được\s+em\s+thực\s+thi\s+xong",
            r"đều\s+đã\s+nhận\s+được\s+thông\s+điệp",
            r"phát\s+sóng\s+đồng\s+loạt",
            r"(đã|vừa)\s+(?:hủy|xóa)\s+kết\s+bạn\s+với",
            r"(đã|vừa)\s+(?:gửi\s+(?:tin\s+nhắn|thông\s+điệp)|gọi\s+huddle)(?:\s+[^\n.!?]{1,40})?\s+(?:cho|tới|đến)",
            r"(đã|vừa)\s+(?:tắt|bật)\s+(?:các\s+)?hiệu\s+ứng",
        ]
        if any(re.search(pat, clean_reply, re.IGNORECASE) for pat in no_ui_hallucination_patterns):
            clean_reply = (
                "Dạ, hệ thống chưa kích hoạt được lệnh thao tác giao diện vừa rồi ạ. "
                "Thầy/Cô vui lòng nhắc lại ngắn gọn màn hình hoặc thao tác muốn thực hiện (ví dụ: 'vào thư viện' hoặc 'nhắn tất cả mọi người') để Quanta thực thi ngay ạ."
            )

    # 4. Chặn triệt để rò rỉ Chain-of-Thought (CoT), internal debug errors từ tool runner
    cot_debug_markers = [
        r"INTERNAL_ERROR",
        r"Tool\s*execution\s*failed",
        r"Mã\s*lỗi\s*:",
        r"Thông\s*báo\s*lỗi\s*:",
        r"Hành\s*động\s*đề\s*xuất\s*:",
        r"Lý\s*do\s*:\s*Lỗi",
        r"Trong\s*trường\s*hợp\s*này\s*,\s*tôi\s*sẽ",
        r"In\s*this\s*case\s*,\s*I\s*will",
        r"Traceback\s*\(most\s*recent",
        r"Thought\s*:",
    ]
    is_sensitive = bool(re.search(r"(18\+|nhạy\s+cảm|khiêu\s+dâm|người\s+lớn|đồi\s+trụy)", (user_message or "") + " " + clean_reply, re.IGNORECASE))
    if any(re.search(pat, clean_reply, re.IGNORECASE) for pat in cot_debug_markers):
        clean_part = ""
        # Nếu phần cuối có lời giải thích tự nhiên của bot mà không chứa mã debug
        split_match = re.search(r'(?:\n\s*|\A)(Rất tiếc|Xin lỗi|Dạ thưa|Dạ,|Chào Thầy|Thưa Thầy)\b.*', clean_reply, re.DOTALL | re.IGNORECASE)
        if split_match:
            cand = split_match.group(0).strip()
            if not any(re.search(pat, cand, re.IGNORECASE) for pat in cot_debug_markers):
                clean_part = cand

        if not clean_part or len(clean_part) < 20:
            if is_sensitive:
                clean_part = (
                    "Dạ thưa Thầy/Cô, yêu cầu này nằm ngoài phạm vi khảo thí và học thuật của nền tảng QuizGen AI. "
                    "Quanta chỉ hỗ trợ soạn thảo đề thi, khai thác tài liệu giảng dạy và nghiệp vụ khảo thí học thuật. "
                    "Xin Thầy/Cô vui lòng cung cấp tài liệu hoặc chủ đề môn học cần hỗ trợ để em phục vụ tốt nhất nhé ạ!"
                )
            else:
                clean_part = (
                    "Dạ thưa Thầy/Cô, yêu cầu này hiện chưa thể thực hiện được hoặc nằm ngoài phạm vi hỗ trợ học thuật của hệ thống. "
                    "Thầy/Cô vui lòng cung cấp thêm thông tin chi tiết hoặc chủ đề tài liệu cần hỗ trợ để Quanta phục vụ tốt nhất nhé ạ!"
                )
        clean_reply = clean_part

    # 5. Chặn rò rỉ tag ghi chú nội bộ và tên hàm/biến kỹ thuật ra văn bản người dùng đọc
    clean_reply = re.sub(
        r"^[ \t]*(?:\[(?:Hệ thống đã phát|Lưu ý hệ thống)[^\]]*\]|\(Ghi chú ngữ cảnh nội bộ[^)]*\))[ \t]*\r?\n?",
        "",
        clean_reply,
        flags=re.IGNORECASE | re.MULTILINE,
    ).strip()

    # Loại bỏ `(` + mã zone kỹ thuật + `)` dư thừa khi đứng sau tên tiếng Việt
    clean_reply = re.sub(
        r"\s*\(\s*`?(?:profile\.modal|app\.sidebar)`?\s*\)",
        "",
        clean_reply,
        flags=re.IGNORECASE,
    )

    internal_dev_tokens = (
        (r"`?\bprofile\.modal\b`?", "Hộp thoại Hồ sơ cá nhân"),
        (r"`?\bapp\.sidebar\b`?", "thanh menu bên trái"),
        (r"`?\bsearch_textbook_rag\b`?", "công cụ tra cứu giáo trình thông minh"),
        (r"\(?\s*Search\s+Textbook\s+RAG\s*\)?", "Tra cứu Giáo trình Thông minh"),
        (r"`?\bpatch_question\b`?", "chỉnh sửa câu hỏi trực tiếp"),
        (r"`?\bcorrectAnswerId\b`?", "đáp án đúng"),
        (r"`?\bcreate_ticket\b`?", "tạo phiếu hỗ trợ"),
        (r"`?\bexecute_virtual_hands\b`?", "Bàn tay ảo"),
        (r"`?\bqgroup-composer-record-btn\b`?", "nút micro ghi âm"),
        (r"`?\bqgroup-header-huddle-btn\b`?", "nút gọi Huddle"),
        (r"`?\bsidebar-profile-btn\b`?", "nút Hồ sơ cá nhân"),
        (r"`?\bqbank-header-code-count-select\b`?", "ô chọn số mã đề"),
    )
    for pat, label_vn in internal_dev_tokens:
        clean_reply = re.sub(pat, label_vn, clean_reply, flags=re.IGNORECASE)

    # Gỡ tag incident recovery / data-testid kỹ thuật bị rò ra văn bản người dùng đọc
    clean_reply = re.sub(r"\[QUANTA_INCIDENT_RECOVERY\]\s*", "", clean_reply, flags=re.IGNORECASE).strip()
    clean_reply = re.sub(
        r"\(?\s*\bdata-testid\s*=\s*[\"'][^\"']+[\"']\s*\)?",
        "",
        clean_reply,
        flags=re.IGNORECASE,
    )
    _ui_testid_pat = (
        r"(?:[a-z][a-z0-9]*-[a-z0-9_-]+-(?:btn|input|select|textarea|link|tab|card|toggle|checkbox|range|switch|modal|panel|item|filter|dropzone|screen|feed|sidebar|file|slider|picker|menu|trigger|form|close|cancel|submit|area|label|drawer|workspace|toolbar|view|control|radio|img)|"
        r"[a-z][a-z0-9]*-(?:modal|sidebar|feed|screen|dropzone|toolbar)|"
        r"(?:qbank|qgroup|aigen|forum|review|upload|snipper|admin|sidebar|topheader|profile|billing|pricing|support|markdown|docpreview|chat|dashboard|textbook)"
        r"-(?:header|config|review|composer|editor|filter|modal|export|import|tab|search|revoke|avatar|card|post|my|library|select)-[a-z0-9_-]+)"
    )
    clean_reply = re.sub(
        rf"\s*\(\s*(?:ID\s*:\s*)?`?{_ui_testid_pat}`?\s*\)",
        "",
        clean_reply,
        flags=re.IGNORECASE,
    )
    clean_reply = re.sub(
        rf"`{_ui_testid_pat}`",
        "nút thao tác trên giao diện",
        clean_reply,
        flags=re.IGNORECASE,
    )
    clean_reply = re.sub(
        rf"(?<![/\w]){_ui_testid_pat}(?![/\w])",
        "nút thao tác trên giao diện",
        clean_reply,
        flags=re.IGNORECASE,
    )

    # 6. Chống nhận vơ đã gửi xong tin nhắn thoại khi Bàn tay ảo chỉ mới mở nút micro
    has_record_voice = any(
        isinstance(a, dict)
        and a.get("type") == "virtual_hands"
        and ((a.get("data") or {}).get("actionType") == "record_voice")
        for a in actions
    )
    if has_record_voice:
        clean_reply = re.sub(
            r"(?:đã|vừa)\s+(?:chọn\s+[^.\n]{0,40}\s+và\s+)?gửi\s+(?:bản\s+ghi\s+)?tin\s+nhắn\s+thoại[^.\n!]*",
            "đã mở sẵn nút ghi âm trên khung chat để Thầy/Cô nói và bấm gửi",
            clean_reply,
            flags=re.IGNORECASE,
        )

    return clean_reply


_MODEL_COOLDOWN_UNTIL: Dict[Tuple[str, str], float] = {}


def clear_model_cooldowns() -> None:
    """Xóa bộ nhớ cooldown của các model Gemini (dùng cho test hoặc khi làm mới pool)."""
    _MODEL_COOLDOWN_UNTIL.clear()


def _generate_step_with_fallback(
    generator: Any,
    system_instruction: str,
    contents: List[Any],
    tools: Any,
    tool_mode: Optional[str] = None,
    token_tally: Optional[Dict[str, int]] = None,
):
    primary_model = getattr(generator, "model_name", "gemini-2.5-flash") or "gemini-2.5-flash"
    candidates = [
        primary_model,
        "gemini-2.5-flash",
        "gemini-flash-latest",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-flash-lite-latest",
        "gemini-2.5-flash-lite",
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
    ]
    _CONGESTED_PREVIEW_MODELS = {"gemini-flash-latest", "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash"}
    _PROMOTE_BLACKLIST = _CONGESTED_PREVIEW_MODELS | {"gemini-3-flash-preview"}
    seen = set()
    unique_cands = [c for c in candidates if not (c in seen or seen.add(c))]

    if hasattr(generator, "acquire_key_ring"):
        keys, start_idx = generator.acquire_key_ring()
    else:
        keys = list(getattr(generator, "api_keys", []) or [""])
        start_idx = int(getattr(generator, "current_key_idx", 0) or 0) % max(1, len(keys))

    max_probes = min(len(keys), MAX_KEY_PROBES_PER_MODEL)
    overall_deadline = time.monotonic() + 50.0
    last_err = None

    for cand in unique_cands:
        now_cand = time.monotonic()
        if now_cand < _MODEL_COOLDOWN_UNTIL.get((cand, "*"), 0.0):
            continue
        if now_cand >= overall_deadline:
            break

        req_timeout = 10.0 if cand in _CONGESTED_PREVIEW_MODELS else 22.0
        probes_made = 0
        for offset in range(len(keys)):
            now_mono = time.monotonic()
            if now_mono < _MODEL_COOLDOWN_UNTIL.get((cand, "*"), 0.0) or now_mono >= overall_deadline:
                break
            if probes_made >= max_probes:
                break

            key_slot = (start_idx + offset) % len(keys)
            active_key = keys[key_slot]
            fp = key_fingerprint(active_key) if active_key else f"slot-{key_slot}"
            if now_mono < _MODEL_COOLDOWN_UNTIL.get((cand, fp), 0.0):
                if not hasattr(generator, "acquire_key_ring") and hasattr(generator, "_rotate_key"):
                    generator._rotate_key()
                continue

            probes_made += 1
            active_mode = tool_mode
            abort_model_on_server = False
            for _mode_try in range(2):
                try:
                    model_kwargs: Dict[str, Any] = {"system_instruction": system_instruction}
                    if tools is not None:
                        model_kwargs["tools"] = [tools]
                        if active_mode:
                            model_kwargs["tool_config"] = {"function_calling_config": {"mode": active_mode}}
                    with _GENAI_CONFIG_LOCK:
                        key_client = get_genai_client_for_key(active_key) if active_key else None
                        if active_key and key_client is None:
                            genai.configure(api_key=active_key)
                        m = genai.GenerativeModel(cand, **model_kwargs)
                        if key_client is not None and hasattr(m, "_client"):
                            m._client = key_client
                    res = m.generate_content(contents=contents, request_options={"timeout": req_timeout, "retry": None})
                    # TUYỆT ĐỐI KHÔNG ghi đè generator.model singleton bằng model gắn prompt/tools riêng của từng request
                    # Không hạ cấp vĩnh viễn primary model xuống lite/unstable preview cho các request tương lai
                    if "lite" not in cand.lower() and cand not in _PROMOTE_BLACKLIST:
                        generator.model_name = cand
                    if token_tally is not None:
                        u = getattr(res, "usage_metadata", None)
                        if u is not None:
                            token_tally["prompt"] = token_tally.get("prompt", 0) + int(getattr(u, "prompt_token_count", 0) or 0)
                            token_tally["completion"] = token_tally.get("completion", 0) + int(getattr(u, "candidates_token_count", 0) or 0)
                    return res
                except Exception as exc:
                    last_err = exc
                    err_l = str(exc).lower()
                    if active_mode and "tool_config" in err_l and _mode_try == 0:
                        active_mode = None
                        continue
                    if any(x in err_l for x in ("429", "quota", "resource_exhausted")):
                        is_daily = any(
                            x in err_l
                            for x in ("perday", "daily", "per_day", "limit: 20", "free_tier_requests")
                        )
                        cooldown_sec = 600.0 if is_daily else 45.0
                        _MODEL_COOLDOWN_UNTIL[(cand, fp)] = time.monotonic() + cooldown_sec
                        if not hasattr(generator, "acquire_key_ring") and hasattr(generator, "_rotate_key"):
                            generator._rotate_key()
                        break
                    if any(x in err_l for x in ("500", "502", "503", "504", "timeout", "deadline", "unavailable")):
                        # 503/timeout là quá tải phía server model của Google: hạ nhiệt model toàn pool 90s thay vì thử lặp nhiều key
                        _MODEL_COOLDOWN_UNTIL[(cand, "*")] = time.monotonic() + 90.0
                        if not hasattr(generator, "acquire_key_ring") and hasattr(generator, "_rotate_key"):
                            generator._rotate_key()
                        abort_model_on_server = True
                        break
                    if "404" in err_l or "not found" in err_l:
                        _MODEL_COOLDOWN_UNTIL[(cand, fp)] = time.monotonic() + 3600.0
                        if not hasattr(generator, "acquire_key_ring") and hasattr(generator, "_rotate_key"):
                            generator._rotate_key()
                        last_err = exc
                        break
                    if not hasattr(generator, "acquire_key_ring") and hasattr(generator, "_rotate_key"):
                        generator._rotate_key()
                    break
            else:
                continue
            if abort_model_on_server:
                break
    if last_err:
        raise last_err
    raise RuntimeError("RATE_LIMIT_COOLDOWN: Các mô hình Gemini tạm thời đang trong thời gian chờ hồi hạn mức.")


_NAV_SCREEN_PATTERNS = [
    ("support", re.compile(r"(?:hỗ\s*trợ|\bsupport\b|ticket|phiếu\s*hỗ\s*trợ)", re.IGNORECASE)),
    ("upload", re.compile(r"(?:thư\s*viện|giáo\s*trình|bước\s*1)", re.IGNORECASE)),
    ("forum", re.compile(r"(?:diễn\s*đàn|forum|bình\s*luận|bài\s*đăng)", re.IGNORECASE)),
    ("qgroup", re.compile(r"(?:q-?group|hội\s*nhóm|tin\s*nhắn|bạn\s*bè)", re.IGNORECASE)),
    ("generate", re.compile(r"(?:sinh\s*đề|bước\s*2|ma\s*trận)", re.IGNORECASE)),
    ("review", re.compile(r"(?:duyệt\s*đề|duyệt\s*câu|bước\s*3)", re.IGNORECASE)),
    ("bank", re.compile(r"(?:ngân\s*hàng\s*đề|bước\s*4)", re.IGNORECASE)),
    ("dashboard", re.compile(r"(?:trang\s*chủ|tổng\s*quan|dashboard)", re.IGNORECASE)),
]


def _infer_explicit_nav_target(message: str) -> Optional[str]:
    msg = (message or "").strip()
    if not msg:
        return None
    has_nav_verb = bool(
        re.search(
            r"(?:^\s*(?:chuyển|mở|vào|qua|sang|tới|đến|quay\s*lại|đi\s*(?:tới|đến|vào)|chỗ\s*(?:để)?))|(?:chuyển\s*(?:thầy|cô|anh|chị|em)?\s*(?:đến|tới|sang|vào)|vào\s+(?:thư\s+viện|diễn\s+đàn|support|hỗ\s+trợ|q-?group|ngân\s+hàng\s+đề))",
            msg,
            re.IGNORECASE,
        )
    )
    if not has_nav_verb:
        return None
    for scr, pat in _NAV_SCREEN_PATTERNS:
        if pat.search(msg):
            return scr
    return None


def _sanitize_agent_history(history: Optional[List[Dict[str, Any]]]) -> Optional[List[Dict[str, Any]]]:
    """Lọc bớt câu trả lời text-only giả lập hành động ở lượt trước để LLM không bắt chước bỏ tool."""
    if not history:
        return history
    cleaned: List[Dict[str, Any]] = []
    poison_re = re.compile(
        r"(vui\s+lòng\s+chờ\s+một\s+chút\s+để\s+em\s+soạn|đã\s+soạn\s+sẵn\s+phiếu|đã\s+mở\s+sẵn\s+diễn\s+đàn|"
        r"sẽ\s+chuyển\s+thầy\s+đến|để\s+em\s+mở\s+thư\s+viện|gặp\s+lỗi\s+khi\s+(?:chuẩn\s+bị|cố\s+gắng\s+mở)|"
        r"đang\s+cho\s+bàn\s+tay\s+ảo\s+thực\s+hiện\s+phát\s+sóng|vừa\s+được\s+em\s+thực\s+thi\s+xong\s+xuôi|"
        r"đều\s+đã\s+nhận\s+được\s+thông\s+điệp|\"actionType\"\s*:\s*\"[^\"]+\")",
        re.IGNORECASE,
    )
    for item in history[-12:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = str(item.get("content") or "")
        if role != "user" and poison_re.search(content):
            cleaned.append({**item, "content": "[Lượt trước chưa kích hoạt được công cụ hệ thống]"})
        else:
            cleaned.append(item)
    return cleaned


_UI_EXAM_WORKFLOW_RE = re.compile(
    r"(?:chạy\s*(?:full\s*)?4\s*bước|full\s*(?:4|bốn|luồng|quy\s*trình)|toàn\s*bộ\s*quy\s*trình|"
    r"(?:tạo|sinh|làm)\s*(?:đề|\d+\s*câu).*?(?:từ\s*sách|từ\s*giáo\s*trình|chương|xuất|bước)|"
    r"exam_generation|bước\s*2\s*sinh\s*đề)",
    re.IGNORECASE,
)
_IN_CHAT_ONLY_GEN_RE = re.compile(
    r"(?:trong\s*(?:khung\s*)?chat|gợi\s*ý\s*(?:vài|mấy)\s*câu|cho\s*xem\s*thử\s*trong\s*chat|propose_exam_blueprint)",
    re.IGNORECASE,
)


def _is_ui_exam_workflow_intent(user_message: str) -> bool:
    """True nếu yêu cầu hướng tới chạy quy trình Exam Studio trên giao diện thay vì sinh chữ trong chat."""
    msg = (user_message or "").strip()
    if not msg or _IN_CHAT_ONLY_GEN_RE.search(msg):
        return False
    return bool(_UI_EXAM_WORKFLOW_RE.search(msg))


_CASUAL_SOCIAL_RE = re.compile(
    r"(?:chào|xin\s*chào|\bhi\b|\bhello\b|cảm\s*ơn|\bthank|làm\s*(?:1\s*|một\s*)?bài\s*thơ|viết\s*thơ|"
    r"sáng\s*tác\s*thơ|kể\s*chuyện|bạn\s*là\s*ai|em\s*tên\s*gì|khỏe\s*không|ngủ\s*ngon|chúc\s*(?:mừng|ngủ|buổi)|"
    r"buổi\s*(?:sáng|trưa|chiều|tối)|trời\s*(?:đẹp|mưa|nắng)|hôm\s*nay\s*thế\s*nào|tạm\s*biệt|\bbye\b)",
    re.IGNORECASE,
)
_DOMAIN_OR_ACTION_RE = re.compile(
    r"(?:giáo\s*trình|\bsách\b|\bchương\b|\btrang\b|câu\s*hỏi|đề\s*thi|sinh\s*đề|tạo\s*đề|làm\s*đề|"
    r"duyệt|ngân\s*hàng|\bword\b|\bdocx\b|\bpdf\b|\bqti\b|\bzip\b|bundle|bloom|4\s*bước|\bfull\b|"
    r"q-?group|nhóm|kết\s*bạn|nhắn\s*tin|huddle|diễn\s*đàn|forum|bài\s*(?:viết|đăng)|"
    r"ticket|hỗ\s*trợ|support|\blỗi\b|thanh\s*toán|\bgói\b|quota|hạn\s*mức|thống\s*kê|số\s*liệu|"
    r"avatar|hồ\s*sơ|bảng\s*giá|hiệu\s*ứng|màn\s*hình|chuyển\s*sang|\bmở\s+|\bbấm\s+|\bnhấn\s+|\bclick\b|"
    r"mật\s*khẩu|đổi\s*mật|bảo\s*mật|voice|mic|thu\s*âm|ghi\s*âm|tính\s*năng|chính\s*sách|hoàn\s*tiền|vietqr|omr|voucher|"
    r"tìm\s+|tra\s*cứu|\blưu\b|ghi\s*nhớ|\bquên\b|nhắc\s*lại|ngày\s*âm|âm\s*lịch|\btết\b|"
    r"tin\s*tức|thông\s*tư|quy\s*chế|giải\s*thích\s*câu|\[QUANTA_INCIDENT_RECOVERY\]|"
    r"chốt|xuất|export|\bfile\b|\btệp\b|tải|gửi|xóa|sửa|đăng|đồng\s*ý|\bok\b|làm\s*đi|tiếp\s*tục|"
    r"tất\s*cả|mọi\s*người|chưa\s*làm|làm\s*lại|thử\s*lại|chạy|bắt\s*đầu)",
    re.IGNORECASE,
)


def _is_casual_chat_intent(message: str, attachments: Any = None) -> bool:
    """True CHỈ khi tin nhắn là chào hỏi/cảm ơn/làm thơ xã giao thuần túy, KHÔNG bao giờ tắt tool cho câu lệnh ngắn."""
    if attachments:
        return False
    msg = (message or "").strip()
    if not msg:
        return False
    if _DOMAIN_OR_ACTION_RE.search(msg):
        return False
    if _CASUAL_SOCIAL_RE.search(msg):
        return True
    return False


def _needs_forced_tool_retry(user_message: str, reply_text: str, collected_actions: List[Dict[str, Any]]) -> bool:
    if collected_actions:
        return False
    msg = (user_message or "").strip()
    rep = (reply_text or "").strip()
    if _infer_explicit_nav_target(msg):
        return True
    if re.search(r"(?:tắt|bật)\s+(?:hiệu\s+ứng|hạt)", msg, re.IGNORECASE):
        return True
    if _is_ui_exam_workflow_intent(msg) and re.search(r"(?:\d+\s*câu|4\s*bước|full|từ\s*sách|từ\s*giáo\s*trình)", msg, re.IGNORECASE):
        return True
    if re.search(r"(?:viết|tạo|lập|gửi)\s*(?:phiếu\s*)?(?:support|hỗ\s*trợ|ticket)|(?:bị\s*lỗi|web\s*lag|chuyển\s*khoản)", msg, re.IGNORECASE) and len(msg) >= 12:
        return True
    if re.search(
        r"(?:đã\s+(?:soạn|tạo|chuẩn\s*bị)\s*(?:xong|sẵn)?\s*(?:thẻ\s+)?(?:phiếu|ticket)|"
        r"bấm\s+(?:vào\s+)?(?:nút\s+)?[\"']?Gửi\s*Ticket[\"']?)",
        rep,
        re.IGNORECASE,
    ):
        return True
    if re.search(
        r"(?:đã\s+(?:soạn|mở|chuyển|hủy|gửi|tạo|tắt|bật)|chờ\s+(?:một\s+)?chút\s+để\s+em\s+(?:soạn|mở)|"
        r"em\s+sẽ\s+(?:chuyển|mở)|để\s+em\s+mở|đang\s+(?:điều\s+khiển|cho|kích\s+hoạt)\s+bàn\s+tay\s+ảo|"
        r"em\s+xin\s+phép\s+điều\s+hướng|đã\s+hoàn\s+tất\s+việc|vừa\s+được\s+em\s+thực\s+thi|"
        r"phát\s+sóng\s+đồng\s+loạt|\"actionType\"\s*:)",
        rep,
        re.IGNORECASE,
    ):
        return True
    if rep.endswith(":") and len(rep) >= 20 and re.search(r"(?:gửi|chuyển|mở|tạo|xuất|duyệt|làm\s+mới|điều\s+hướng)", rep, re.IGNORECASE):
        return True
    return False


_FULL_4STEP_INTENT_RE = re.compile(
    r"(?:4\s*bước|full\s*(?:4|bốn|luồng|quy\s*trình)?|toàn\s*bộ\s*quy\s*trình|từ\s*đầu\s*đến\s*(?:cuối|xuất)|"
    r"duyệt.*?(?:xuất|ngân\s*hàng)|sang\s*bước\s*4|(?:xuất|export|tải)\s*(?:file|đề)?\s*(?:word|docx|pdf|qti|zip)?)",
    re.IGNORECASE,
)
_EXPORT_INTENT_RE = re.compile(
    r"(?:xuất|export|tải\s*(?:file|đề)|word|docx|pdf|qti|zip)",
    re.IGNORECASE,
)


def _detect_export_format(user_message: str, actions: List[Dict[str, Any]]) -> str:
    """Suy ra định dạng xuất Bước 4 ưu tiên từ action sẵn có hoặc yêu cầu người dùng (tránh nhầm đuôi .pdf của tên giáo trình)."""
    for act in actions:
        data = act.get("data") or {}
        if data.get("actionType") == "manage_question_bank":
            fmt = str((data.get("payload") or {}).get("format") or "").strip().lower()
            if fmt in ("docx", "pdf", "qti", "zip", "bundle"):
                return fmt
    # Loại bỏ phần đuôi mở rộng tên file giáo trình như "HH2-1.pdf" trước khi dò định dạng xuất
    msg_no_ext = re.sub(r"\.(?:pdf|docx?|pptx?|txt|md|xlsx?|zip)\b", "", (user_message or "").lower())
    if re.search(r"\b(bundle)\b|gói\s*khảo\s*thí|gói\s*quizgen", msg_no_ext):
        return "bundle"
    if re.search(r"\b(?:word|docx)\b", msg_no_ext):
        return "docx"
    if re.search(r"(?:xuất|export|tải|file|ra)\s*(?:dạng\s*|file\s*)?(?:pdf)\b|\bpdf\b", msg_no_ext):
        return "pdf"
    if re.search(r"\b(qti|zip|scorm|canvas|moodle)\b", msg_no_ext):
        return "qti"
    return "docx"


def ensure_full_4step_virtual_hand_chain(
    collected_actions: List[Dict[str, Any]],
    user_message: str,
) -> List[Dict[str, Any]]:
    """Đảm bảo chuỗi action Bàn tay ảo đầy đủ cho quy trình 4 bước và cặp chuyển Bước 3 -> chờ Bước 4 -> Xuất."""
    if not collected_actions:
        return collected_actions

    exam_gen_actions: List[Dict[str, Any]] = []
    review_waits: List[Dict[str, Any]] = []
    review_actions: List[Dict[str, Any]] = []
    bank_waits: List[Dict[str, Any]] = []
    bank_actions: List[Dict[str, Any]] = []
    other_before: List[Dict[str, Any]] = []
    other_after: List[Dict[str, Any]] = []

    seen_exam_gen = False
    for act in collected_actions:
        if not isinstance(act, dict):
            continue
        atype = act.get("type")
        data = act.get("data") or {}
        vh_type = data.get("actionType") if atype == "virtual_hands" else None

        if vh_type == "exam_generation":
            seen_exam_gen = True
            exam_gen_actions.append(act)
        elif vh_type == "wait_for":
            payload = data.get("payload") or {}
            wait_screen = str(payload.get("waitScreen") or "").lower()
            selector = str(payload.get("selector") or "").lower()
            if wait_screen == "review" or "review-" in selector:
                review_waits.append(act)
            elif wait_screen == "bank" or "qbank-" in selector:
                bank_waits.append(act)
            elif seen_exam_gen or review_actions:
                other_after.append(act)
            else:
                other_before.append(act)
        elif vh_type == "review_workspace_action":
            review_actions.append(act)
        elif vh_type == "manage_question_bank":
            bank_actions.append(act)
        else:
            if seen_exam_gen or review_actions or bank_actions:
                other_after.append(act)
            else:
                other_before.append(act)

    export_fmt = _detect_export_format(user_message, bank_actions)
    export_selector = (
        '[data-testid="qbank-header-export-pdf-btn"]'
        if export_fmt == "pdf"
        else '[data-testid="qbank-header-export-qti-btn"]'
        if export_fmt in ("qti", "zip")
        else '[data-testid="qbank-header-export-docx-btn"]'
    )

    if not exam_gen_actions:
        has_proceed_only = any(
            str(((a.get("data") or {}).get("payload") or {}).get("reviewAction") or "").lower() == "proceed_to_bank"
            for a in review_actions
        )
        if has_proceed_only and bank_actions and not bank_waits:
            bank_waits = [
                {
                    "type": "virtual_hands",
                    "data": {
                        "targetScreen": "bank",
                        "intentSummary": "Chờ mở Bước 4 Ngân hàng Đề & nút Xuất đề",
                        "actionType": "wait_for",
                        "targetName": "Bước 4 Ngân hàng Đề",
                        "payload": {
                            "waitScreen": "bank",
                            "selector": export_selector,
                            "timeoutMs": 60000,
                        },
                    },
                }
            ]
            return other_before + review_actions + bank_waits + bank_actions + other_after
        return collected_actions

    wants_full_4step = bool(_FULL_4STEP_INTENT_RE.search(user_message or "")) or bool(review_actions or bank_actions)
    if not wants_full_4step:
        return collected_actions

    wants_export = bool(_EXPORT_INTENT_RE.search(user_message or "")) or bool(bank_actions)

    if not review_waits:
        review_waits = [
            {
                "type": "virtual_hands",
                "data": {
                    "targetScreen": "review",
                    "intentSummary": "Chờ AI sinh câu hỏi xong và chuyển sang Bước 3 Duyệt đề",
                    "actionType": "wait_for",
                    "targetName": "Bước 3 Duyệt đề",
                    "payload": {
                        "waitScreen": "review",
                        "selector": '[data-testid="review-proceed-export-btn"]',
                        "timeoutMs": 0,
                    },
                },
            }
        ]

    # Nếu LLM chỉ chọn approve_all mà quên proceed_to_bank, bổ sung proceed_to_bank để mở Bước 4
    has_proceed = any(
        str(((a.get("data") or {}).get("payload") or {}).get("reviewAction") or "").lower() == "proceed_to_bank"
        for a in review_actions
    )
    if not has_proceed:
        review_actions.append(
            {
                "type": "virtual_hands",
                "data": {
                    "targetScreen": "review",
                    "intentSummary": "Duyệt toàn bộ câu hỏi và chuyển sang Bước 4 Ngân hàng Đề",
                    "actionType": "review_workspace_action",
                    "targetName": "Chuyển sang Bước 4 Xuất đề",
                    "payload": {"reviewAction": "proceed_to_bank"},
                },
            }
        )

    if not bank_waits:
        bank_waits = [
            {
                "type": "virtual_hands",
                "data": {
                    "targetScreen": "bank",
                    "intentSummary": "Chờ mở Bước 4 Ngân hàng Đề & nút Xuất đề",
                    "actionType": "wait_for",
                    "targetName": "Bước 4 Ngân hàng Đề",
                    "payload": {
                        "waitScreen": "bank",
                        "selector": export_selector,
                        "timeoutMs": 120000,
                    },
                },
            }
        ]

    if wants_export and not bank_actions:
        fmt_label = (
            "PDF"
            if export_fmt == "pdf"
            else "Gói khảo thí Bundle"
            if export_fmt == "bundle"
            else "QTI/ZIP"
            if export_fmt in ("qti", "zip")
            else "Word (.docx)"
        )
        bank_actions = [
            {
                "type": "virtual_hands",
                "data": {
                    "targetScreen": "bank",
                    "intentSummary": f"Xuất đề thi ra file {fmt_label} tại Bước 4",
                    "actionType": "manage_question_bank",
                    "targetName": f"Xuất đề {fmt_label}",
                    "payload": {
                        "bankAction": "export",
                        "format": export_fmt,
                    },
                },
            }
        ]

    return (
        other_before
        + exam_gen_actions
        + review_waits
        + review_actions
        + bank_waits
        + bank_actions
        + other_after
    )


async def run_copilot_agent(
    generator: Any,
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    context: Optional[Dict[str, Any]] = None,
    attachments: Optional[List[Dict[str, Any]]] = None,
    academic_memory: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Chạy Agentic ReAct loop (non-streaming) và trả về reply + actions + ragSources."""
    final_result: Dict[str, Any] = {}
    async for ev in run_copilot_agent_stream(
        generator=generator,
        message=message,
        history=history,
        context=context,
        attachments=attachments,
        academic_memory=academic_memory,
    ):
        if ev.get("type") == "done":
            final_result = {
                "reply": ev.get("reply", ""),
                "actions": ev.get("actions", []),
                "suggestedActions": ev.get("suggestedActions", []),
                "ragSources": ev.get("ragSources", []),
                "usage": ev.get("usage") or {},
                "routing": ev.get("routing") or {},
                "telemetry": ev.get("telemetry") or {},
            }
    return final_result


async def run_copilot_agent_stream(
    generator: Any,
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    context: Optional[Dict[str, Any]] = None,
    attachments: Optional[List[Dict[str, Any]]] = None,
    academic_memory: Optional[Dict[str, Any]] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Async generator chạy vòng lặp ReAct Native Function Calling và phát SSE events."""
    if not generator.model:
        generator._init_model()

    ctx = context or {}
    screen = ctx.get("currentScreen", "dashboard")
    screen_label = ctx.get("screenLabel", "Không gian làm việc")
    user_name = ctx.get("userName", "anh/chị")
    suggestions = _extract_suggestions(message, screen)

    if not generator.model:
        offline_msg = (
            f"Chào {user_name}! Quanta đang chạy ở chế độ Ngoại tuyến tại **{screen_label}**. "
            "Vui lòng kiểm tra cấu hình `GEMINI_API_KEY` để kích hoạt đầy đủ công cụ Agentic."
        )
        yield {"type": "chunk", "text": offline_msg}
        yield {"type": "done", "reply": offline_msg, "actions": [], "suggestedActions": suggestions, "ragSources": []}
        return

    yield {"type": "status", "status": "thinking", "message": "Quanta đang phân tích yêu cầu..."}

    # Smart Router: Nếu người dùng đang chất vấn/thắc mắc về kết quả (sao lại ra, đây là... mà),
    # tạm thời không kích hoạt các tool tạo thẻ hành động đề thi (propose_exam_blueprint, prepare_exam_import)
    # để ưu tiên phân tích chuyên môn và giải thích học thuật có lập trường
    is_critique_or_questioning = bool(
        re.search(r"(sao\s+lại|sao\s+ra|đây\s+là.*?mà|ủa\s+sao|không\s+phải|nhầm\s+rồi|sao\s+đề\s+lại)", message, re.IGNORECASE)
    )

    safe_history = _sanitize_agent_history(history)
    ctx_work = dict(ctx)
    is_casual = _is_casual_chat_intent(message, attachments)
    route_info = (
        {"domains": ["general_admin"], "allowed_tools": None, "allowed_screens": ["dashboard"], "route_mode": "casual_bypass", "confidence": 1.0}
        if is_casual
        else await asyncio.to_thread(route_intent, message, screen, safe_history)
    )
    system_instruction = await asyncio.to_thread(
        _build_agent_system_instruction,
        ctx_work,
        academic_memory,
        message,
        safe_history,
        route_info,
    )
    contents: List[Any] = generator._build_gemini_contents(message, safe_history, attachments)
    if is_casual:
        tools = None
    else:
        tools = get_copilot_tool_declarations(allowed_tools=route_info.get("allowed_tools"))
        if is_critique_or_questioning and tools is not None:
            excluded_critique = {"propose_exam_blueprint", "prepare_exam_import"}
            tools = genai.protos.Tool(
                function_declarations=[fd for fd in tools.function_declarations if fd.name not in excluded_critique]
            )
    if tools is not None and _is_ui_exam_workflow_intent(message):
        excluded_for_ui = {"generate_questions_from_doc", "propose_exam_blueprint"}
        tools = genai.protos.Tool(
            function_declarations=[fd for fd in tools.function_declarations if fd.name not in excluded_for_ui]
        )
        system_instruction += (
            "\n\nLỆNH THỰC THI UI TRỰC TIẾP: Người dùng đang yêu cầu chạy quy trình tạo đề trực tiếp trên Exam Studio. "
            "HÃY GỌI NGAY `execute_virtual_hands(actionType='exam_generation', targetScreen='generate', payload={'bookName': ..., 'chapterTitle': ..., 'questionCount': ...})` "
            "(KHÔNG gọi `generate_questions_from_doc` hay `propose_exam_blueprint`, KHÔNG tốn thời gian tự đọc/tự sinh câu hỏi trong khung chat)."
        )

    collected_actions: List[Dict[str, Any]] = []
    collected_rag_sources: List[Dict[str, Any]] = []
    seen_rag = set()
    final_reply = ""
    forced_retry_done = False
    failed_tool_counts: Dict[str, int] = {}
    token_tally: Dict[str, int] = {"prompt": 0, "completion": 0}
    t_agent_start = time.perf_counter()
    tool_trace_events: List[Dict[str, Any]] = []
    tool_errors: List[str] = []
    verifier_flags: List[str] = []

    async def _call_llm_with_heartbeat(active_tools: Any, mode: Optional[str] = None):
        if mode is None:
            task = asyncio.create_task(
                asyncio.to_thread(_generate_step_with_fallback, generator, system_instruction, contents, active_tools, None, token_tally)
            )
        else:
            task = asyncio.create_task(
                asyncio.to_thread(_generate_step_with_fallback, generator, system_instruction, contents, active_tools, mode, token_tally)
            )
        while not task.done():
            done_set, _ = await asyncio.wait({task}, timeout=4.0)
            if not done_set:
                yield {"type": "ping"}
        yield {"type": "_llm_result", "response": task.result()}

    try:
        for _step in range(MAX_AGENT_STEPS):
            response = None
            async for ev in _call_llm_with_heartbeat(tools):
                if ev.get("type") == "ping":
                    yield ev
                else:
                    response = ev["response"]
            fn_calls = _extract_function_calls(response)
            if not fn_calls:
                cand_text = _extract_text(response)
                if (
                    not forced_retry_done
                    and tools is not None
                    and _needs_forced_tool_retry(message, cand_text, collected_actions)
                ):
                    forced_retry_done = True
                    cand_list = getattr(response, "candidates", None) or []
                    if cand_list and getattr(cand_list[0], "content", None):
                        contents.append(cand_list[0].content)
                    contents.append(
                        genai.protos.Content(
                            role="user",
                            parts=[
                                genai.protos.Part(
                                    text=(
                                        "HỆ THỐNG BẮT BUỘC GỌI CÔNG CỤ: Tuyệt đối KHÔNG trả lời chữ suông, KHÔNG tự bịa json ra text, "
                                        "và KHÔNG hứa hẹn khi chưa phát function_call. "
                                        "Hãy gọi ngay tool thực thi tương ứng (`execute_virtual_hands`, `export_questions_docx`, hoặc `prepare_support_ticket`)."
                                    )
                                )
                            ],
                        )
                    )
                    retry_resp = None
                    async for ev in _call_llm_with_heartbeat(tools, "ANY"):
                        if ev.get("type") == "ping":
                            yield ev
                        else:
                            retry_resp = ev["response"]
                    fn_calls = _extract_function_calls(retry_resp)
                    if fn_calls:
                        response = retry_resp
                    else:
                        final_reply = _extract_text(retry_resp) or cand_text
                        break
                else:
                    final_reply = cand_text
                    break

            # Đưa model turn (chứa function_call) vào hội thoại
            contents.append(response.candidates[0].content)

            fn_response_parts = []
            hit_repeat_error_breaker = False
            for fc in fn_calls:
                tool_name = fc.name
                raw_fc_args = getattr(fc, "args", None)
                tool_args = _proto_to_python(raw_fc_args) if raw_fc_args else {}
                if not isinstance(tool_args, dict):
                    tool_args = {}
                sig = f"{tool_name}:{json.dumps(tool_args, sort_keys=True, ensure_ascii=False)}"
                if failed_tool_counts.get(sig, 0) >= 2:
                    hit_repeat_error_breaker = True
                    fn_response_parts.append(
                        genai.protos.Part(
                            function_response=genai.protos.FunctionResponse(
                                name=tool_name,
                                response={
                                    "result": {
                                        "error": "CIRCUIT_BREAKER: Lệnh giống hệt đã thất bại nhiều lần, hãy báo rõ sự thật cho giảng viên hoặc đổi hướng khác."
                                    }
                                },
                            )
                        )
                    )
                    continue
                yield {
                    "type": "status",
                    "status": "tool_call",
                    "tool": tool_name,
                    "message": TOOL_STATUS_LABELS.get(tool_name, f"Đang thực thi {tool_name}..."),
                }
                t_tool_0 = time.perf_counter()
                exec_out = await execute_copilot_tool(
                    name=tool_name,
                    raw_args=tool_args,
                    context=ctx_work,
                    user_message=message,
                    generator=generator,
                )
                tool_ms = int(round((time.perf_counter() - t_tool_0) * 1000))
                if exec_out.get("action"):
                    collected_actions.append(exec_out["action"])
                if isinstance(exec_out.get("actions"), list):
                    collected_actions.extend([a for a in exec_out["actions"] if isinstance(a, dict)])
                res_obj = exec_out.get("result", {})
                err_code = str(res_obj.get("error") or "") if isinstance(res_obj, dict) else ""
                tool_trace_events.append({
                    "name": tool_name,
                    "argsSig": str(sig)[:120],
                    "ok": not bool(err_code),
                    "errorCode": err_code[:80] if err_code else "",
                    "latencyMs": tool_ms,
                })
                if err_code:
                    tool_errors.append(f"{tool_name}:{err_code[:80]}")
                if isinstance(res_obj, dict) and res_obj.get("error") and not exec_out.get("action") and not exec_out.get("actions"):
                    failed_tool_counts[sig] = failed_tool_counts.get(sig, 0) + 1
                else:
                    failed_tool_counts[sig] = 0
                for src in exec_out.get("rag_sources") or []:
                    key = (src.get("documentName"), src.get("pageNumber"))
                    if key not in seen_rag:
                        seen_rag.add(key)
                        collected_rag_sources.append(src)

                fn_response_parts.append(
                    genai.protos.Part(
                        function_response=genai.protos.FunctionResponse(
                            name=tool_name,
                            response=_sanitize_for_proto({"result": res_obj}),
                        )
                    )
                )

            contents.append(genai.protos.Content(role="user", parts=fn_response_parts))
            if hit_repeat_error_breaker and not final_reply:
                break

        if not final_reply:
            # Nếu đã chạm MAX_AGENT_STEPS mà bước cuối vẫn là tool_call, tổng hợp câu trả lời cuối không cần tools
            synth_resp = None
            async for ev in _call_llm_with_heartbeat(None):
                if ev.get("type") == "ping":
                    yield ev
                else:
                    synth_resp = ev["response"]
            final_reply = _extract_text(synth_resp)

        if not final_reply:
            final_reply = "Quanta đã hoàn tất xử lý và chuẩn bị các thẻ thao tác bên dưới."

        # Fallback tất định nếu lệnh điều hướng màn hình / tắt bật hiệu ứng rõ ràng nhưng LLM vẫn sót action
        if not collected_actions and tools is not None:
            if re.search(r"(?:tắt|bật)\s+(?:các\s+)?(?:hiệu\s+ứng|hạt)", message, re.IGNORECASE):
                want_on = bool(re.search(r"bật", message, re.IGNORECASE)) and not bool(re.search(r"tắt", message, re.IGNORECASE))
                pt_out = await execute_copilot_tool(
                    name="execute_virtual_hands",
                    raw_args={
                        "targetScreen": screen,
                        "actionType": "toggle_particles",
                        "intentSummary": "Bật hiệu ứng hạt nền" if want_on else "Tắt hiệu ứng hạt nền",
                        "payload": {"enabled": want_on},
                    },
                    context=ctx,
                    user_message=message,
                    generator=generator,
                )
                if pt_out.get("action"):
                    collected_actions.append(pt_out["action"])
                    final_reply = "Dạ vâng, em đã bật lại hiệu ứng hạt nền cho Thầy/Cô rồi ạ!" if want_on else "Dạ vâng, em đã tắt hiệu ứng hạt nền để giao diện gọn mượt hơn cho Thầy/Cô rồi ạ!"
            else:
                inferred_nav = _infer_explicit_nav_target(message)
                if inferred_nav:
                    nav_out = await execute_copilot_tool(
                        name="execute_virtual_hands",
                        raw_args={
                            "targetScreen": inferred_nav,
                            "actionType": "navigate",
                            "intentSummary": f"Chuyển sang màn hình {inferred_nav}",
                            "payload": {},
                        },
                        context=ctx,
                        user_message=message,
                        generator=generator,
                    )
                    if nav_out.get("action"):
                        collected_actions.append(nav_out["action"])
                        final_reply = f"Dạ vâng, em đã chuyển Thầy/Cô sang màn hình **{inferred_nav}** rồi đó ạ!"

        # Fallback: nếu LLM lỡ viết ```action:...``` trong text, trích xuất + gate an toàn
        clean_reply, legacy_actions = generator._extract_and_validate_actions(final_reply)
        for la in legacy_actions:
            la["data"] = apply_safe_action_gating(la.get("type", ""), la.get("data") or {}, message)
            collected_actions.append(la)

        # Tự động hoàn tất chuỗi 4 bước nếu người dùng yêu cầu full quy trình / duyệt & xuất mà LLM dừng ở Bước 2
        collected_actions = ensure_full_4step_virtual_hand_chain(collected_actions, message)

        reply_out = clean_reply or final_reply
        # Tách thẻ gợi ý câu hỏi động [[FOLLOWUPS: "..." | "..."]] nếu LLM có sinh ra
        followup_match = re.search(r"\[\[\s*FOLLOWUPS\s*:\s*(.+?)\s*\]\]", reply_out, re.IGNORECASE | re.DOTALL)
        if followup_match:
            raw_items = followup_match.group(1).strip()
            parsed_followups: List[str] = []
            if raw_items.startswith("["):
                try:
                    arr = json.loads(raw_items)
                    if isinstance(arr, list):
                        parsed_followups = [str(x).strip().strip('"\'') for x in arr if str(x).strip()]
                except Exception:
                    parsed_followups = []
            if not parsed_followups:
                parsed_followups = [
                    part.strip().strip('"\' ')
                    for part in re.split(r"\s*\|\s*", raw_items)
                    if part.strip().strip('"\' ')
                ]
            if parsed_followups:
                suggestions = parsed_followups[:3]
            reply_out = re.sub(r"\s*\[\[\s*FOLLOWUPS\s*:.*?\]\]\s*", "", reply_out, flags=re.IGNORECASE | re.DOTALL).strip()

        # Áp dụng Verifier kiểm duyệt tính trung thực trước khi stream hoặc trả về
        reply_before_verify = reply_out
        reply_out = verify_and_sanitize_reply(reply_out, collected_actions, message)
        if reply_out != reply_before_verify:
            verifier_flags.append("verifier_sanitized")

        # Phát từng đoạn ngắn để UI streaming mượt mà
        chunk_size = 120
        for i in range(0, len(reply_out), chunk_size):
            yield {"type": "chunk", "text": reply_out[i : i + chunk_size]}

        p_tok = int(token_tally.get("prompt") or 0)
        c_tok = int(token_tally.get("completion") or 0)
        if p_tok + c_tok == 0:
            p_tok = max(80, len((message or "") + (system_instruction or "")[:1600]) // 4)
            c_tok = max(25, len(reply_out or "") // 4)
        total_latency_ms = int(round((time.perf_counter() - t_agent_start) * 1000))
        action_types_out = [
            str((a.get("data") or {}).get("actionType") or a.get("type") or "")
            for a in collected_actions
            if isinstance(a, dict)
        ]

        yield {
            "type": "done",
            "reply": reply_out,
            "actions": collected_actions,
            "suggestedActions": suggestions,
            "ragSources": collected_rag_sources[:8],
            "routing": {
                "domains": route_info.get("domains") or [],
                "routeMode": route_info.get("route_mode") or "fallback_all",
                "toolCount": len(tools.function_declarations) if tools is not None else 0,
            },
            "telemetry": {
                "latencyMs": total_latency_ms,
                "calledTools": tool_trace_events,
                "toolErrors": tool_errors,
                "actionTypes": action_types_out,
                "verifierFlags": verifier_flags,
                "incidentTriggered": "[QUANTA_INCIDENT_RECOVERY]" in (message or ""),
            },
            "usage": {
                "promptTokens": p_tok,
                "completionTokens": c_tok,
                "totalTokens": p_tok + c_tok,
                "model": getattr(generator, "model_name", "gemini-2.5-flash") or "gemini-2.5-flash",
            },
        }
    except Exception as exc:
        print(f"[COPILOT-AGENT] Error: {exc}")
        err_l = str(exc).lower()
        is_quota_429 = any(x in err_l for x in ("429", "quota", "resource_exhausted", "rate_limit_cooldown"))
        if is_quota_429:
            err_msg = (
                "Dạ hệ thống AI Gemini (Free Tier) vừa chạm giới hạn lượt gọi/phút tạm thời. "
                "Thầy/Cô vui lòng chờ khoảng 15–30 giây rồi gửi lại, hoặc bổ sung thêm API Key dự phòng vào "
                "`GEMINI_API_KEYS` để Quanta tự xoay key tức thì ạ."
            )
        else:
            err_msg = (
                f"Quanta đã tiếp nhận yêu cầu về *\"{message}\"*, nhưng kết nối AI đang gặp gián đoạn tạm thời ({exc}). "
                "Thầy/Cô vui lòng thử lại sau giây lát ạ."
            )
        yield {"type": "chunk", "text": err_msg}
        yield {
            "type": "done",
            "reply": err_msg,
            "actions": [],
            "suggestedActions": suggestions,
            "ragSources": collected_rag_sources[:8],
            "routing": {
                "domains": route_info.get("domains") or [],
                "routeMode": route_info.get("route_mode") or "fallback_all",
                "toolCount": len(tools.function_declarations) if tools is not None else 0,
            },
            "telemetry": {
                "latencyMs": int(round((time.perf_counter() - t_agent_start) * 1000)),
                "calledTools": tool_trace_events,
                "toolErrors": tool_errors + [f"agent_exception:{'quota_429' if is_quota_429 else str(exc)[:80]}"],
                "actionTypes": [],
                "verifierFlags": verifier_flags,
                "incidentTriggered": "[QUANTA_INCIDENT_RECOVERY]" in (message or ""),
                "isQuota429": is_quota_429,
            },
            "usage": {
                "promptTokens": int(token_tally.get("prompt") or 0),
                "completionTokens": int(token_tally.get("completion") or 0),
                "totalTokens": int(token_tally.get("prompt") or 0) + int(token_tally.get("completion") or 0),
                "model": getattr(generator, "model_name", "gemini-2.5-flash") or "gemini-2.5-flash",
            },
        }
