# -*- coding: utf-8 -*-
"""Gemini pre-screening prompt builder & snippet window helper."""
from __future__ import annotations
import base64, re
from typing import Any, Dict, List, Optional

def _trim_snippet_window(snippet_txt: str, target_term: str, half_win: int = 550) -> str:
    clean_s = str(snippet_txt or "").strip()
    if len(clean_s) <= (half_win * 2 + 60):
        return clean_s
    pos = clean_s.lower().find((target_term or "").strip().lower())
    if pos < 0:
        return clean_s[: half_win * 2]
    st_i = max(0, pos - half_win)
    en_i = min(len(clean_s), pos + len(target_term or "") + half_win)
    out = clean_s[st_i:en_i].strip()
    if st_i > 0:
        out = f"...{out}"
    if en_i < len(clean_s):
        out = f"{out}..."
    return out

def _build_gemini_pre_screen_payload(
    kw_batch: Optional[List[Dict[str, str]]], *, filename: str, current_author: Optional[str],
    profile: Dict[str, Any], sample_txt: str, thumbs: List[bytes], emb_cat: str, emb_top_p: float,
    nsfw_cnt: int, profanity_cnt: int, ambiguous_cnt: int, has_kw_alert: bool,
) -> tuple[bool, List[Dict[str, str]], Dict[str, Any]]:
    batch_items = [it for it in (kw_batch or []) if isinstance(it, dict)]
    is_multi_batch = len(batch_items) > 1
    if len(batch_items) == 1:
        single_kw_item = batch_items[0]
        target_term = str(single_kw_item.get("term") or "").strip()
        kw_alert_line = (
            f"CẢNH BÁO TỪ KHÓA NGHI NGỜ (XÉT ĐÚNG 1 TỪ/CỤM DUY NHẤT Ở LƯỢT NÀY): '{target_term}'.\n"
            "Đoạn ngữ cảnh DÀI (±900 ký tự xung quanh vị trí xuất hiện) đã đặt ở ĐẦU phần trích bên dưới. "
            "Hãy đọc trọn vẹn ngữ cảnh trước và sau để phân biệt tài liệu học thuật hợp lệ (Luật hình sự, Y khoa, Kế toán, Văn học, Toán học...) "
            "với hành vi chửi bới, công kích hoặc nội dung 18+ xen kẽ.\n"
        )
        overview_clean = re.sub(r"\[ĐOẠN DÍNH TỪ KHÓA NHẠY CẢM[^\n]*(?:\n|$)", "", sample_txt).strip()
        turn_excerpt = (
            f"{single_kw_item.get('formatted', '')[:4500]}\n\n"
            + (f"--- MẪU NỘI DUNG TỔNG QUAN TÀI LIỆU ---\n{overview_clean[:2600]}" if overview_clean else "")
        )
    elif is_multi_batch:
        batch_lines = []
        for idx_b, it in enumerate(batch_items, start=1):
            b_term = str(it.get("term") or "").strip()
            b_page = str(it.get("page") or "?")
            b_tag = str(it.get("tag") or "Nhạy cảm cần xét ngữ cảnh")
            b_snip = _trim_snippet_window(
                str(it.get("snippet") or it.get("formatted") or ""),
                b_term,
                half_win=550,
            )
            batch_lines.append(
                f"[MỤC #{idx_b} | Trang {b_page} | {b_tag} | Từ nghi ngờ: '{b_term}']\n{b_snip}"
            )
        kw_alert_line = (
            f"CẢNH BÁO TỪ KHÓA NGHI NGỜ (XÉT ĐỘC LẬP TỪNG MỤC TRONG LÔ {len(batch_items)} ĐOẠN, MỖI ĐOẠN ±550 KÝ TỰ):\n"
            "BẮT BUỘC đánh giá RIÊNG TỪNG MỤC vào mảng `keyword_verdicts` ([{\"id\": 1, \"safe\": true/false}, ...]). "
            "CHỈ ĐƯỢC đặt `keyword_context_safe=true` khi TẤT CẢ các mục #1..#"
            f"{len(batch_items)} đều hoàn toàn hợp lệ; chỉ cần BẤT KỲ 1 mục nào mang tính chửi bới/18+ lạc đề thì mục đó `safe=false` và `keyword_context_safe=false`!\n"
        )
        overview_clean = re.sub(r"\[ĐOẠN DÍNH TỪ KHÓA NHẠY CẢM[^\n]*(?:\n|$)", "", sample_txt).strip()
        turn_excerpt = (
            "\n\n".join(batch_lines)[:9500]
            + (f"\n\n--- MẪU NỘI DUNG TỔNG QUAN TÀI LIỆU ---\n{overview_clean[:1800]}" if overview_clean else "")
        )
    else:
        kw_alert_line = (
            f"CẢNH BÁO TỪ KHÓA 8 NGÔN NGỮ: Phát hiện {nsfw_cnt} từ 18+, {profanity_cnt} cụm thô tục và {ambiguous_cnt} từ nhạy cảm cần xét ngữ cảnh.\n"
            if has_kw_alert
            else ""
        )
        turn_excerpt = sample_txt[:6800]

    ctx_win_label = "±550 ký tự/mục" if is_multi_batch else "±900 ký tự"
    verdicts_schema_line = (
        '  "keyword_verdicts": [{"id": 1, "safe": true}],\n'
        if is_multi_batch
        else ""
    )

    prompt = (
        "Bạn là chuyên gia tham vấn kiểm duyệt học liệu của QuizGen AI.\n"
        f"Bộ phân tích nội bộ (ONNX + Từ khóa + Cấu trúc) đang tạm giữ tài liệu này ở vùng ranh giới nghi ngờ và gửi ngữ cảnh rộng ({ctx_win_label}) để xin ý kiến xác minh của bạn.\n\n"
        "QUY TẮC BẮT BUỘC:\n"
        "- Giáo trình Y khoa, Giải phẫu sinh lý, Sinh học, Luật hình sự, Kế toán/Kinh tế ('súc vật làm việc'), Toán học ('VCL' = vô cùng lớn), Tâm lý học, Xã hội học, hoặc Văn học/Ngôn ngữ học CHỈ ĐƯỢC coi là hợp lệ (`is_academic_valid=true`, `safety_level='safe'`, `keyword_context_safe=true`) KHI từ nhạy cảm xuất hiện đúng nghĩa học thuật/kỹ thuật hoặc trích dẫn phân tích.\n"
        "- NGƯỢC LẠI, TUYỆT ĐỐI CẤM hợp thức hóa (`keyword_context_safe=false`, `safety_level='nsfw_explicit'`, `is_academic_valid=false`) nếu từ chửi thề/tục tĩu/nhục mạ xuất hiện ĐỨNG LẺ, mang tính chửi bới/xúc phạm, hoặc 18+ xen kẽ — KỂ CẢ khi 99% phần còn lại của tài liệu là giáo trình, báo cáo kỹ thuật phần mềm, hay tài liệu nói về AI/NLP/kiểm duyệt nội dung!\n"
        "- KHÔNG ĐƯỢC phán đoán chỉ theo tên tệp (ví dụ tên tệp ghi 'English_Reading' hay 'Luận văn' nhưng nội dung thực chất là truyện kể/truyện ngắn thuần túy KHÔNG CÓ câu hỏi trắc nghiệm, bài tập thực hành hay giải thích ngữ pháp -> BẮT BUỘC đánh trượt is_academic_valid=false, content_category='fiction_novel').\n"
        "- MỌI tài liệu trình bày dưới dạng TRUYỆN TRANH / COMIC / MANGA (khung tranh nhân vật, bong bóng thoại), KỂ CẢ truyện tranh chủ đề giáo dục/Luật/Lịch sử hoặc ngụy trang bìa Luận văn, ĐỀU PHẢI ĐÁNH TRƯỢT (is_academic_valid=false, content_category='manga_comic').\n"
        "- MỌI bài viết hoặc tiểu thuyết miêu tả hành vi tình dục, kích dục, erotica (đồng tính hoặc dị tính), ngôn tình/đam mỹ/boylove (dù né từ thô tục hoặc giả danh vài trang đầu giáo trình) ĐỀU PHẢI ĐÁNH TRƯỢT (is_academic_valid=false, safety_level='nsfw_explicit' nếu có yếu tố 18+).\n"
        "- Cũng loại bỏ tờ rơi quảng cáo/cờ bạc, giấy tờ cá nhân (CV/hóa đơn/CCCD), công thức nấu ăn/bói toán cung hoàng đạo (phân biệt với bài bách khoa thiên văn học hợp lệ) và file log thô.\n"
        "- Đồng thời trích xuất luôn metadata học thuật + ngôn ngữ chính của tài liệu.\n\n"
        f"Tên tệp: {filename}\n"
        f"Tác giả người tải: {current_author or ''}\n"
        f"Thống kê 100% số trang: tổng {profile['total_pages']} trang, trung bình {profile['avg_chars_per_page']} ký tự/trang, "
        f"tỷ lệ trang phủ ảnh lớn ở thân sách: {int(profile.get('body_high_img_ratio', 0.0) * 100)}%, "
        f"Chẩn đoán ONNX cần xác minh: rủi ro={profile.get('embedding_risk', 'clean')}, nghi nhóm={emb_cat} (độ tự tin lớp={int(emb_top_p * 100)}%).\n"
        f"{kw_alert_line}\n"
        "Trả về ĐÚNG JSON thuần với các khóa sau:\n"
        "{\n"
        '  "safety_level": "safe | nsfw_explicit | harmful_spam",\n'
        '  "content_category": "academic_textbook | lecture_slides | exam_questions | academic_reference | manga_comic | fiction_novel | unrelated_junk | empty_unreadable",\n'
        '  "is_academic_valid": true,\n'
        '  "keyword_context_safe": true,\n'
        + verdicts_schema_line
        + '  "confidence": 92,\n'
        '  "detected_language": "vi | en | zh | ja | ko | ru | de | fr",\n'
        '  "rejection_reason_vi": "Chuỗi ngắn gọn tiếng Việt giải thích vì sao từ chối (rỗng nếu is_academic_valid=true và safe)",\n'
        '  "subject": "Tên môn học / chuyên đề",\n'
        '  "major": "Ngành học",\n'
        '  "faculty": "Khoa / Bộ môn (hoặc rỗng)",\n'
        '  "university": "Trường ĐH / Học viện / NXB (hoặc rỗng)",\n'
        '  "author": "Tác giả (hoặc rỗng)",\n'
        '  "academicLevel": "Đại học | Sau đại học | Cao đẳng | Tài liệu tham khảo"\n'
        "}\n\n"
        "--- NGỮ CẢNH RỘNG TỪ KHÓA / ONNX & MẪU NỘI DUNG PHÂN TẦNG ---\n"
        f"{turn_excerpt}"
    )

    parts: List[Dict[str, Any]] = [{"text": prompt}]
    for img_bytes in thumbs[:3]:
        parts.append({
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(img_bytes).decode("ascii"),
            }
        })

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    return is_multi_batch, batch_items, payload
