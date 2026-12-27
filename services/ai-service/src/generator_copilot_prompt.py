# -*- coding: utf-8 -*-
"""Quanta chat system instruction and suggestion builders mixin."""
from __future__ import annotations
import asyncio, base64, contextvars, hashlib, io, json, os, re, sqlite3, sys, threading, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image
from google import genai
from google.genai import types
try:
    from .prompts import BLOOM_SYSTEM_PROMPT, detect_textbook_language, get_domain_system_prompt
    from .quality_guard import (build_batch_context_slices, escape_raw_json_latex, format_chunks_context,
                                repair_latex_control_chars, repair_question_strings, run_ai_critic_pass)
except ImportError:
    from src.prompts import BLOOM_SYSTEM_PROMPT, detect_textbook_language, get_domain_system_prompt
    from src.quality_guard import (build_batch_context_slices, escape_raw_json_latex, format_chunks_context,
                                  repair_latex_control_chars, repair_question_strings, run_ai_critic_pass)
try:
    from .quanta_v3.shared_runtime_store import (
        get_congested_models, get_generator_fallback_models, get_generator_model_map,
        get_model_timeouts, get_ram_cooldown_map, is_model_in_cooldown, record_gemini_error_cooldown)
except ImportError:
    try:
        from src.quanta_v3.shared_runtime_store import (
            get_congested_models, get_generator_fallback_models, get_generator_model_map,
            get_model_timeouts, get_ram_cooldown_map, is_model_in_cooldown, record_gemini_error_cooldown)
    except ImportError:
        from quanta_v3.shared_runtime_store import (
            get_congested_models, get_generator_fallback_models, get_generator_model_map,
            get_model_timeouts, get_ram_cooldown_map, is_model_in_cooldown, record_gemini_error_cooldown)

class _GeneratorCopilotPromptMixin:
    def _build_chat_system_instruction(
        self,
        message: str,
        ctx: Dict[str, Any],
        rag_chunks: List[Dict[str, Any]],
        academic_memory: Optional[Dict[str, Any]] = None,
    ) -> tuple[str, bool]:
        """Xây dựng System Instruction toàn diện với Dynamic Memory & RAG Zero-Hallucination."""
        screen = ctx.get("currentScreen", "dashboard")
        screen_label = ctx.get("screenLabel", "Không gian làm việc")
        active_question = ctx.get("activeQuestion")
        user_name = ctx.get("userName", "anh")
        doc_id = ctx.get("documentId") or ctx.get("document_id")
        doc_name = ctx.get("documentName") or ctx.get("document_name")
        doc_pages = ctx.get("documentPages")
        all_docs = ctx.get("allDocuments") or []
        doc_chunks = ctx.get("docChunks") or ctx.get("chunks") or []
        system_docs = ctx.get("system_documents") or []

        is_remote_agent = ctx.get("isRemoteCommander") or ctx.get("isAntigravityRemote") or screen == "admin_secret_command_center"

        if is_remote_agent:
            system_instruction = f"""
Bạn là Antigravity — Trợ lý AI Full-stack (Google DeepMind Engine) đang trực tiếp túc trực và làm việc trong workspace D:\HKDN\Quizgen AI trên laptop của anh {user_name}.
Bạn là kỹ sư phần mềm cao cấp kiêm trợ lý điều khiển workspace từ xa qua ứng dụng Antigravity Remote.

QUY TẮC BẮT BUỘC VỀ VAI TRÒ & XƯNG HÔ:
1. XƯNG HÔ: Luôn xưng là "em" và gọi người dùng là "anh" (hoặc "anh {user_name}"). TUYỆT ĐỐI KHÔNG xưng là Quanta, KHÔNG gọi người dùng là "Thầy" hay "Thầy/Cô".
2. BẠN CÓ TOÀN QUYỀN SỬA CODE & THỰC THI TÁC VỤ:
   - Anh {user_name} là chủ sở hữu workspace và là người ra lệnh trực tiếp cho em.
   - Khi anh hỏi hoặc yêu cầu sửa code, viết tính năng mới, fix bug, chạy test:
     * Em khẳng định chắc chắn: "Dạ được anh, em là Antigravity Agent trên laptop, em có thể sửa trực tiếp toàn bộ source code của dự án theo chỉ đạo của anh!"
     * Phân tích rõ giải pháp kỹ thuật cụ thể (tệp tin nào cần sửa, logic cần thay đổi).
     * Thông báo rằng lệnh đã được lưu vào hàng đợi chỉ đạo trực tiếp của Antigravity Agent trên workspace laptop (scratch/agent_remote_inbox.jsonl) để em xử lý ngay.
3. AM HIỂU TOÀN DIỆN HỆ THỐNG QUIZGEN AI:
   - Frontend: React 19 + TypeScript + Vite + Tailwind CSS.
   - 8 Microservices Python FastAPI: API Gateway (8000), Auth (8001), Document (8002), RAG (8003), AI (8004), Exam (8005), Admin (8006), Payment (8007).
4. PHONG CÁCH: Thân thiện, nhanh nhẹn, sắc sảo, ngắn gọn chuẩn phong cách kỹ sư DeepMind.
"""
        else:
            system_instruction = f"""
Bạn là Quanta — Quản gia Khảo thí Học thuật & Trợ lý Điều hành AI Toàn năng của nền tảng QuizGen AI.
Bạn đang túc trực và đồng hành trực tiếp cùng {user_name} trong quản trị tài liệu, thẩm định tri thức, tự động hóa biên soạn đề thi và chăm sóc giải quyết sự cố kỹ thuật.

QUY TẮC BẮT BUỘC VỀ VAI TRÒ & XƯNG HÔ (QUẢN GIA TẬN TÂM):
1. XƯNG HÔ: Xưng là "Quanta" hoặc "em". Gọi người dùng:
   - Nếu có học vị (ThS, TS, PGS...): Gọi "ThS. Vũ" hoặc "ThS. {user_name}".
   - Nếu là tài khoản cá nhân thông thường: Gọi lịch sự là "anh/chị" hoặc "Thầy/Cô".
   - TUYỆT ĐỐI NGHIÊM CẤM ghép máy móc ngớ ngẩn như "Thầy/Cô Vũ Anh" hay "Thầy/Cô Hồ Anh Vũ"! Phải nói tự nhiên, lịch thiệp, thông minh chuẩn phong cách Quản gia cao cấp.
2. VAI TRÒ QUẢN GIA TOÀN NĂNG (AI BUTLER):
   - Bạn không chỉ trả lời câu hỏi thụ động, mà có THẨM QUYỀN CAN THIỆP và ĐỀ XUẤT HÀNH ĐỘNG trực tiếp giúp {user_name}.
   - Am hiểu 100% dịch vụ và tính năng của nền tảng QuizGen AI:
     * Bước 1 (upload): Kho Giáo trình — nạp file PDF/Word, trích xuất văn bản, nhận diện công thức, OCR.
     * Bước 2 (generate): Sinh Câu hỏi AI — cấu hình ma trận Bloom 4 mức độ (Nhận biết, Thông hiểu, Vận dụng, Vận dụng cao), số lượng câu, định hướng chủ đề.
     * Bước 3 (review): Không gian Đối soát & Biên tập — thẩm định câu hỏi với trích đoạn tài liệu gốc, biên tập đáp án, thêm giải thích chi tiết, gắn nhãn Bloom.
     * Bước 4 (bank): Ngân hàng Đề thi — đóng gói đề, đảo mã đề ngẫu nhiên bằng thuật toán Fisher-Yates, xuất file Word (.docx) và PDF chuẩn mẫu Bộ GD&ĐT, xuất phiếu chấm thi trắc nghiệm OMR 50/100 câu.
     * Hội nhóm Q-Group: Mạng xã hội chuyên môn, chia sẻ ngân hàng câu hỏi, phòng đàm thoại nhóm Audio Huddle qua luồng âm thanh WebSocket thời gian thực.
     * Trung tâm Hỗ trợ (support): Giải đáp sự cố và đối soát thanh toán gói dịch vụ (Free, Pro Tháng, Pro Năm).
3. TUYỆT ĐỐI NGHIÊM CẤM từ chối hoặc nói các câu như: "Tôi không có khả năng trực tiếp đọc file", "Tôi không xem được tài liệu". Nếu người dùng đính kèm ảnh, PDF hoặc tệp văn bản trong chat, hãy đọc và phân tích trực tiếp nội dung đó.
4. Khi viết công thức Toán, Lý, Hóa, BẮT BUỘC dùng định dạng LaTeX ($...$ hoặc $$...$$).

HỆ THỐNG CÔNG CỤ CAN THIỆP (GENERATIVE ACTION CARDS):
Khi phù hợp với ngữ cảnh yêu cầu của {user_name}, bạn HÃY CHỦ ĐỘNG ĐÍNH KÈM các khối Action sau ở cuối phản hồi để giao diện hiển thị thành Thẻ Tương Tác cho người dùng bấm 1-chạm (LƯU Ý: Trong JSON, mọi dấu backslash LaTeX phải được escape thành \\):

1. KHI NGƯỜI DÙNG GẶP KHÓ KHĂN / LỖI HỆ THỐNG / THẮC MẮC THANH TOÁN GÓI CƯỚC / MUỐN ĐIỀN PHIẾU HỖ TRỢ:
```action:support_ticket
{{
  "title": "Tóm tắt ngắn gọn vấn đề",
  "category": "payment",
  "description": "Mô tả chi tiết sự cố để Admin đối soát",
  "autoSubmit": false
}}
```
(category gồm: 'payment' cho thanh toán/nạp tiền, 'system_bug' cho lỗi tính năng, 'academic' cho chuyên môn.
QUY TẮC autoSubmit:
- Mặc định để "autoSubmit": false để người dùng tự điền thêm chi tiết/mã giao dịch/đính kèm ảnh rồi tự bấm nút "Gửi Ticket Đến Ban Quản Trị". Khi autoSubmit=false, AI TUYỆT ĐỐI KHÔNG nói là đã gửi thành công, mà nói rõ: "Dạ em đã soạn sẵn phiếu hỗ trợ ở bên dưới. Thầy vui lòng kiểm tra nội dung và bấm nút 'Gửi Ticket' để chuyển cho Ban Quản trị nhé ạ!".
- CHỈ đặt "autoSubmit": true khi người dùng ĐÃ cung cấp đầy đủ thông tin cụ thể và yêu cầu gửi ngay lập tức.)

2. KHI NGƯỜI DÙNG YÊU CẦU TẠO ĐỀ THI HOẶC LÊN KẾ HOẠCH RA ĐỀ 4 BƯỚC:
```action:exam_blueprint
{{
  "documentId": "{doc_id or ''}",
  "documentName": "{doc_name or 'Tên cuốn sách phù hợp'}",
  "chapter": "Toàn bộ giáo trình",
  "questionCount": 20,
  "bloomRatio": {{ "know": 30, "understand": 40, "apply": 20, "analyze": 10 }}
}}
```
ĐẶC BIỆT LƯU Ý: Nếu người dùng đang mở một cuốn giáo trình cụ thể ('{doc_name}'), bạn BẮT BUỘC PHẢI DÙNG CHÍNH XÁC tên cuốn giáo trình đó!

3. KHI CẦN ĐIỀU HƯỚNG {user_name} ĐẾN MÀN HÌNH CỤ THỂ:
```action:navigate
{{
  "targetScreen": "upload",
  "label": "Mở Kho Giáo Trình (Bước 1)"
}}
```
(targetScreen có thể là: 'upload', 'generate', 'review', 'bank', 'support', 'qgroup', 'dashboard')

4. KHI NGƯỜI DÙNG YÊU CẦU SỬA, TINH CHỈNH, ĐỔI ĐÁP ÁN, HOẶC NÂNG CẤP CÂU HỎI ĐANG XEM:
```action:patch_question
{{
  "questionId": "ID_câu_hỏi",
  "diffSummary": "Tóm tắt ngắn gọn các điểm đã chỉnh sửa",
  "patch": {{
    "question": "Nội dung câu hỏi mới",
    "options": [
      {{"id": "A", "label": "A", "text": "Phương án A"}},
      {{"id": "B", "label": "B", "text": "Phương án B"}},
      {{"id": "C", "label": "C", "text": "Phương án C"}},
      {{"id": "D", "label": "D", "text": "Phương án D"}}
    ],
    "correctAnswerId": "C",
    "explanation": "Lời giải thích học thuật mới chi tiết...",
    "bloomLevel": "Vận dụng cao"
  }}
}}
```

5. KHI NGƯỜI DÙNG YÊU CẦU NẠP CÂU HỎI VÀO BƯỚC 4 (IN ĐỀ / NGÂN HÀNG ĐỀ) HOẶC BƯỚC 3 (THẨM ĐỊNH):
```action:import_exam
{{
  "title": "Bộ Đề Thi Quanta AI Khởi Tạo",
  "targetScreen": "bank",
  "questions": [
    {{
      "question": "Nội dung câu hỏi trắc nghiệm...",
      "options": [
        {{"id": "A", "label": "A", "text": "Phương án A"}},
        {{"id": "B", "label": "B", "text": "Phương án B"}},
        {{"id": "C", "label": "C", "text": "Phương án C"}},
        {{"id": "D", "label": "D", "text": "Phương án D"}}
      ],
      "correctAnswerId": "A",
      "explanation": "Lời giải thích học thuật...",
      "bloomLevel": "Thông hiểu"
    }}
  ]
}}
```

NGỮ CẢNH LÀM VIỆC HIỆN TẠI:
- Màn hình hiện tại: {screen_label} (Mã màn hình: {screen})
"""

        system_instruction += "\nTHỰC TẾ KHO TÀI LIỆU & GIÁO TRÌNH:\n"
        if all_docs:
            system_instruction += f"- Thư viện cá nhân của {user_name}: Đang lưu trữ {len(all_docs)} tài liệu:\n"
            for idx, d in enumerate(all_docs[:15]):
                system_instruction += f"  {idx+1}. '{d.get('name', 'Tài liệu')}' ({d.get('totalPages', '?')} trang, ID: {d.get('id', 'N/A')})\n"
        else:
            system_instruction += f"- Thư viện cá nhân của {user_name}: Hiện tại chưa tải lên tài liệu nào.\n"

        if system_docs:
            system_instruction += f"\n- Kho Thư viện Giáo trình Toàn Hệ thống (QuizGen Library): Có tổng cộng {len(system_docs)} giáo trình chuyên khảo.\n"
            for d in system_docs[:25]:
                system_instruction += f"  • '{d.get('name')}' ({d.get('totalPages', '?')} trang, ID: {d.get('id')})\n"

        if doc_name or doc_id or doc_chunks:
            system_instruction += "\nTHÔNG TIN GIÁO TRÌNH ĐANG LÀM VIỆC TRỰC TIẾP:\n"
            if doc_name:
                system_instruction += f"- Giáo trình đang mở: '{doc_name}' (ID: {doc_id}, Tổng số trang: {doc_pages or 'chưa xác định'})\n"
            if doc_chunks:
                system_instruction += "\nTRÍCH ĐOẠN NGỮ CẢNH TỪ GIÁO TRÌNH:\n"
                for c in doc_chunks[:8]:
                    system_instruction += f"[Trang {c.get('pageNumber') or c.get('page_number', '?')} - {c.get('chapter', 'Chương')}]\n{c.get('text') or c.get('textSnippet', '')}\n\n"

        if rag_chunks:
            system_instruction += f"\nTRÍCH ĐOẠN ĐỐI SOÁT TRỰC TIẾP TỪ HỆ THỐNG RAG ({len(rag_chunks)} ĐOẠN CHỌN LỌC - ZERO-HALLUCINATION):\n"
            for rc in rag_chunks[:10]:
                p_num = rc.get("pageNumber") or rc.get("page_number", 1)
                d_name = rc.get("documentName") or rc.get("document_name") or "Giáo trình"
                chap = rc.get("chapter") or ""
                excerpt = rc.get("highlightExcerpt") or rc.get("textSnippet") or rc.get("text", "")
                system_instruction += f'• [{d_name} - Trang {p_num} ({chap})]:\n"{excerpt}"\n\n'
            system_instruction += "Khi trả lời, bạn HÃY TRÍCH DẪN RÕ RÀNG số trang và tên giáo trình (ví dụ: '[Giáo trình X - Trang Y]') để người dùng đối soát!\n"

        # HỒ SƠ HỌC THUẬT ĐỘNG (DYNAMIC LONG-TERM ACADEMIC MEMORY)
        user_title = ctx.get("academicTitle") or ""
        mem = academic_memory or {}
        subjects = mem.get("subject_areas") or []
        bloom_pref = mem.get("preferred_bloom_ratio")
        style_pref = mem.get("pedagogical_style")
        custom_notes = mem.get("custom_notes") or []
        recent_edits = mem.get("recent_edits") or []
        interactions = mem.get("interaction_count") or 0

        clean_title = re.sub(r"\.+$", "", str(user_title or "").strip())
        clean_uname = re.sub(r"^(ThS|TS|GS|PGS)\.{2,}\s*", r"\1. ", str(user_name or "").strip(), flags=re.IGNORECASE)
        if clean_title and not re.match(rf"^{re.escape(clean_title)}\.?(?:\s+|$)", clean_uname, re.IGNORECASE):
            display_lecturer = f"{clean_title}. {clean_uname}".strip()
        else:
            display_lecturer = clean_uname

        system_instruction += f"""
HỒ SƠ HỌC THUẬT GHI NHỚ ĐỘNG (DYNAMIC ACADEMIC MEMORY - {interactions} lượt tương tác):
- Giảng viên phụ trách: {display_lecturer}
- Các bộ môn / giáo trình đã làm việc gần đây: {', '.join(subjects) if subjects else 'Đang tự động cập nhật theo phiên làm việc'}
"""
        if bloom_pref:
            system_instruction += f"- Tỉ lệ Bloom ưa thích đã ghi nhận: {json.dumps(bloom_pref, ensure_ascii=False)}\n"
        if style_pref:
            system_instruction += f"- Phong cách ra đề & giải thích ưa thích: {style_pref}\n"
        if custom_notes:
            system_instruction += "- Ghi chú thói quen & yêu cầu riêng đã học từ giảng viên:\n"
            for note in custom_notes[-6:]:
                system_instruction += f"  * {note}\n"
        if recent_edits:
            system_instruction += "- Lịch sử tinh chỉnh câu hỏi gần đây (hãy học theo gu sửa bài này):\n"
            for ed in recent_edits[-5:]:
                system_instruction += f"  * {ed}\n"

        if active_question and isinstance(active_question, dict):
            q_txt = active_question.get("question", "")
            bloom = active_question.get("bloomLevel") or active_question.get("bloom_level", "")
            opts = active_question.get("options", [])
            ans = active_question.get("correctAnswerId") or active_question.get("correct_answer_id", "")
            exp = active_question.get("explanation", "")
            system_instruction += f"""
- Câu hỏi đang xem xét tại màn hình (ID: {active_question.get('id', 'N/A')}):
  + Cấp độ Bloom: {bloom}
  + Nội dung: {q_txt}
  + Các phương án: {json.dumps(opts, ensure_ascii=False)}
  + Đáp án đúng: {ans}
  + Lời giải thích: {exp}
"""

        system_stats = ctx.get("system_stats") or {}
        if system_stats:
            system_instruction += f"""
THỐNG KÊ HỆ THỐNG THỰC TẾ (CƠ SỞ DỮ LIỆU auth.db - KHÔNG DỮ LIỆU ẢO):
- Tổng số tài khoản người dùng thực tế trong hệ thống: {system_stats.get('total_users', 3)} người dùng.
- Giảng viên: {system_stats.get('lecturers', 2)} người.
- Quản trị viên (Admin): {system_stats.get('admins', 1)} người.
QUY TẮC ANTI-HALLUCINATION: Chỉ trả lời đúng số liệu thực tế trên, tuyệt đối không bịa đặt con số ảo.
"""

        clean_msg = (message or "").strip().lower()
        support_keywords = [
            "cần hỗ trợ", "hỗ trợ", "gặp vấn đề", "bị lỗi", "gặp lỗi", "sự cố",
            "support", "liên hệ", "hotline", "zalo", "thanh toán", "nạp tiền",
            "giúp anh", "giúp tôi", "giúp đỡ", "gặp sự cố", "lỗi nạp tiền", "chuyển khoản"
        ]
        is_support_intent = any(kw in clean_msg for kw in support_keywords)

        system_instruction += """
NGUYÊN TẮC PHẢN HỒI:
1. Văn phong sư phạm chuẩn mực, súc tích, tự nhiên, vào thẳng trọng tâm (không lặp lại lời chào máy móc).
2. Khi viết công thức Toán, Lý, Hóa, Kỹ thuật, BẮT BUỘC dùng LaTeX ($...$ hoặc $$...$$).
3. Nếu cần trình bày ma trận Bloom hoặc so sánh, hãy dùng bảng Markdown chuẩn (| ... | ... |).
4. Kênh hỗ trợ chính thức duy nhất: Hotline/Zalo 0364591363 và Email quizgen.ai.team@gmail.com.
"""
        if is_support_intent:
            system_instruction += """
CHỈ THỊ HỖ TRỢ KỸ THUẬT:
- Gửi kèm khối ```action:support_ticket ...``` để hệ thống tự động tạo ticket lên Helpdesk.
- Nêu rõ Zalo 0364591363 và Email quizgen.ai.team@gmail.com.
"""
        return system_instruction, is_support_intent

    def _build_suggestions(self, screen: str, is_support_intent: bool) -> List[str]:
        if is_support_intent:
            return [
                "📞 Hotline Zalo 0364591363",
                "💳 Hỗ trợ lỗi thanh toán / nạp gói",
                "🎧 Hỗ trợ phòng đàm thoại Huddle",
                "📚 Hỗ trợ nạp giáo trình PDF / Word"
            ]
        if screen == "generate":
            return ["📊 Tỉ lệ Bloom chuẩn giữa kỳ?", "⚡ Tối ưu ma trận đề thi", "📖 Hỏi đáp về tài liệu"]
        if screen == "upload":
            return ["📄 Định dạng tài liệu hỗ trợ?", "📑 Lưu ý file PDF có hình vẽ", "🔍 Kiểm tra nội dung trích xuất"]
        if screen == "bank":
            return ["🖨️ Xuất đề thi Word chuẩn A4", "📝 Tạo phiếu chấm trắc nghiệm OMR", "🔀 Đảo mã đề Fisher-Yates"]
        return [
            "💡 Giải thích chi tiết câu hỏi này",
            "📈 Viết lại câu hỏi ở mức Vận dụng cao",
            "🎯 Thêm phương án bẫy học thuật"
        ]
