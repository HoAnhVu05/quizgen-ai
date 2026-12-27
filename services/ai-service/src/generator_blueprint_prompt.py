# -*- coding: utf-8 -*-
"""Blueprint section prompt, type spec, and Bloom requirement builder."""
from __future__ import annotations
from typing import Any, Callable, Dict, List, Optional, Tuple


def build_blueprint_section_prompt_fn(
    *, q_type: str, answer_mode: str, count: int, sec_score: float, sec: Dict[str, Any],
    default_ratios: Dict[str, float], textbook_name: str, sec_context_window: str,
    images_prompt_desc: str, guidance_text: str, sec_title: str, sec_instruction: str,
    lang_reminder: str, extract_bloom_ratios: Callable, allocate_bloom_counts: Callable,
    target_lang: str = "vi", cloze_mode: bool = False, sec_id: str = "", sec_passage: str = "",
) -> Tuple[str, str, Dict[str, float], Dict[str, int], Callable[[int, str, Optional[str]], str]]:
    if q_type == "TRUE_FALSE_GROUP":
        if target_lang != "vi":
            tf_mode_note = (
                "- MCQ_OMR FORMAT (A, B, C, D): Besides 'statements' (a, b, c, d), you MUST also include 'options' with 4 A/B/C/D combinations using T/F labels (NEVER Vietnamese Đ/S!), e.g. A: \"a-T, b-F, c-T, d-F\", B: \"a-T, b-T, c-F, d-F\", C: \"a-F, b-T, c-T, d-F\", D: \"a-F, b-F, c-T, d-T\". Vary which option (A, B, C, or D) matches the true/false flags, and set 'correctAnswerId' accordingly."
                if answer_mode == "MCQ_OMR"
                else "- DO NOT generate A/B/C/D 'options' for this section."
            )
        else:
            tf_mode_note = (
                "- HÌNH THỨC TÔ OMR (A, B, C, D): Ngoài 'statements' (a, b, c, d), BẮT BUỘC tạo thêm trường 'options' gồm ĐÚNG 4 phương án tổ hợp A, B, C, D (ví dụ A: \"a-Đ, b-S, c-Đ, d-S\", B: \"a-Đ, b-Đ, c-S, d-S\", C: \"a-S, b-Đ, c-Đ, d-S\", D: \"a-S, b-S, c-Đ, d-Đ\") sao cho CHÍNH XÁC 1 phương án khớp 100% với 4 cờ 'isCorrect' của 'statements' (trộn đa dạng vị trí đáp án đúng vào A, B, C hoặc D, tránh lặp lại mãi đáp án A), ghi trong 'correctAnswerId'."
                if answer_mode == "MCQ_OMR"
                else "- TUYỆT ĐỐI KHÔNG sinh phương án A, B, C, D cho phần này (thí sinh đánh dấu Đúng / Sai trực tiếp theo từng ý a, b, c, d)."
            )
        type_spec = f"""
    LOẠI CÂU HỎI: ĐÚNG / SAI 4 Ý ({'CHỌN TỔ HỢP OMR A–D' if answer_mode == 'MCQ_OMR' else 'CHUẨN BỘ GD&ĐT 2025' if answer_mode == 'OMR_2025' else 'ĐÁNH DẤU TRỰC TIẾP TRÊN GIẤY'}).
    - Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi.
    - Mỗi câu hỏi gồm 1 đề dẫn ('question') và trường 'statements' chứa ĐÚNG 4 nhận định a, b, c, d độc lập.
    - Mỗi nhận định trong 'statements' gồm: {{"id": "stmt-a", "label": "a", "text": "Nội dung nhận định", "isCorrect": true/false, "explanation": "Giải thích vì sao đúng/sai"}}.
    - BẮT BUỘC phân bổ cân bằng cả nhận định ĐÚNG (true) lẫn nhận định SAI (false) (ví dụ 2 Đúng – 2 Sai hoặc 1 Đúng – 3 Sai hoặc 3 Đúng – 1 Sai). TUYỆT ĐỐI KHÔNG đặt cả 4 ý đều true hoặc đều false, và kiểm tra logic 'isCorrect' khớp 100% với nội dung nhận định.
    {tf_mode_note}
    """
    elif q_type == "GROUP_PASSAGE":
        passage_hint = ""
        if sec_passage and sec_passage.get("content"):
            passage_hint = f"SỬ DỤNG BÀI ĐỌC SAU:\nTiêu đề: {sec_passage.get('title')}\nNội dung: {sec_passage.get('content')}"
        elif cloze_mode:
            passage_hint = (
                f"CHẾ ĐỘ ĐOẠN VĂN ĐỤC LỖ (CLOZE PASSAGE):\n"
                f"- Tạo 01 đoạn văn học thuật/ngữ cảnh dài 120-220 từ có CHÍNH XÁC {count} chỗ trống được đánh số liên tiếp từ (1) ______ đến ({count}) ______.\n"
                f"- Đặt 'isCloze': true bên trong 'passageData'."
            )
        else:
            passage_hint = "Hãy tự trích xuất hoặc tổng hợp 01 bài đọc học thuật/tình huống thực tế (Passage) 150-250 từ từ ngữ cảnh học liệu."

        if answer_mode == "WRITTEN":
            passage_q_rule = (
                "- HÌNH THỨC TỰ LUẬN / TỰ ĐIỀN TRÊN GIẤY:\n"
                "  + TUYỆT ĐỐI KHÔNG sinh các phương án A, B, C, D ('options': []).\n"
                "  + Nếu là Cloze đục lỗ (1)..(N): mỗi câu i là yêu cầu điền đúng từ/cụm từ vào chỗ trống (i), đặt đáp án chuẩn trong 'shortAnswer' (ngắn gọn, chính xác) + 'explanation'.\n"
                "  + Nếu là Đọc hiểu tự luận: mỗi câu hỏi mở yêu cầu phân tích từ bài đọc, đặt đáp án mẫu trong 'sampleAnswer' (hoặc 'shortAnswer') + 'explanation'."
            )
        else:
            passage_q_rule = (
                "- HÌNH THỨC TRẮC NGHIỆM OMR (A, B, C, D):\n"
                "  + Mỗi câu hỏi có ĐÚNG 4 lựa chọn A, B, C, D ('options') và 1 'correctAnswerId' (nếu là Cloze thì các phương án phải là từ/cụm từ tự nhiên điền vào ĐÚNG chỗ trống (i))."
            )

        type_spec = f"""
    LOẠI CÂU HỎI: CHÙM CÂU HỎI THEO BÀI ĐỌC / ĐỤC LỖ CLOZE / TÌNH HUỐNG (PASSAGE).
    {passage_hint}
    - Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi gắn với đoạn văn trên theo đúng thứ tự từ 1 đến {count}.
    - Trong mỗi câu hỏi, kèm trường 'passageData': {{"id": "pass-{sec_id}", "title": "Tiêu đề đoạn văn", "content": "Toàn văn đoạn văn", "isCloze": {str(cloze_mode).lower()}}}.
    {passage_q_rule}
    """
    elif q_type == "SHORT_ANSWER":
        if answer_mode == "MCQ_OMR":
            type_spec = f"""
    LOẠI CÂU HỎI: ĐIỀN KHUYẾT / TRẢ LỜI NGẮN THEO KIỂU TRẮC NGHIỆM OMR (4 LỰA CHỌN A, B, C, D).
    - Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi điền khuyết (dạng câu có chỗ trống ____ hoặc câu hỏi tính nhanh / viết lại câu ngắn).
    - Mỗi câu hỏi BẮT BUỘC có ĐÚNG 4 phương án A, B, C, D ('options') và 1 'correctAnswerId' để thí sinh tô lên phiếu OMR A–D, kèm 'explanation'.
    """
        elif answer_mode == "OMR_2025":
            type_spec = f"""
    LOẠI CÂU HỎI: TRẢ LỜI NGẮN ĐIỀN SỐ CHUẨN BỘ GD&ĐT 2025 (CHỈ NHẬN SỐ TỐI ĐA 4 KÝ TỰ).
    - Bạn PHẢI sinh CHÍNH XÁC {count} bài toán tính toán hoặc định lượng.
    - QUY TẮC BẮT BUỘC: Đáp án chốt trong trường 'shortAnswer' PHẢI LÀ SỐ THUẦN TÚY chỉ gồm các ký tự số '0-9', dấu âm '-' hoặc dấu phẩy thập phân ',' (TỐI ĐA 4 KÝ TỰ, ví dụ: "42", "-15", "3,5", "0,25"). TUYỆT ĐỐI CẤM trả về chữ, đơn vị hay cụm từ tiếng Việt trong 'shortAnswer'.
    - Kèm 'explanation' chi tiết từng bước tính và KHÔNG tạo phương án A, B, C, D.
    """
        else:
            type_spec = f"""
    LOẠI CÂU HỎI: TỰ LUẬN NGẮN / ĐIỀN ĐÁP ÁN TRỰC TIẾP TRÊN GIẤY.
    - Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi (có thể là điền từ khóa, điền giá trị, hoàn thành phát biểu, hoặc viết lại câu ngắn).
    - Mỗi câu hỏi gồm đề bài ('question'), ĐÁP ÁN NGẮN BẮT BUỘC trong trường 'shortAnswer' (chuỗi string hoặc số KHÁC RỖNG, TUYỆT ĐỐI KHÔNG ĐỂ null hay trống), kèm 'explanation' chi tiết.
    - TUYỆT ĐỐI KHÔNG tạo các phương án A, B, C, D.
    """
    elif q_type == "MULTIPLE_RESPONSE":
        if answer_mode == "WRITTEN":
            type_spec = f"""
    LOẠI CÂU HỎI: NHIỀU Ý ĐÚNG (TỰ LUẬN LIỆT KÊ VÀ GIẢI THÍCH TRÊN GIẤY).
    - Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi.
    - Trong phần 'question', nêu rõ vấn đề và liệt kê 4 nhận định (1), (2), (3), (4), yêu cầu thí sinh chỉ ra tất cả các nhận định ĐÚNG và giải thích ngắn gọn lý do.
    - Ghi rõ đáp án chuẩn và giải thích trong 'sampleAnswer' + 'explanation'. TUYỆT ĐỐI KHÔNG tạo phương án A, B, C, D.
    """
        else:
            type_spec = f"""
    LOẠI CÂU HỎI: TRẮC NGHIỆM NHIỀU Ý ĐÚNG (DẠNG TỔ HỢP CHUẨN PHIẾU TÔ OMR A/B/C/D).
    - Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi.
    - Trong phần 'question', liệt kê 4 nhận định/mệnh đề đánh số rõ ràng (1), (2), (3), (4) (hoặc (1), (2), (3)) rồi hỏi thí sinh tổ hợp nào ĐÚNG (hoặc SAI).
    - Trong phần 'options', tạo ĐÚNG 4 phương án A, B, C, D là các TỔ HỢP số hiệu (ví dụ: A. "(1), (2), (3)", B. "(2), (3)", C. "(1), (4)", D. "Cả (1), (2), (3), (4)" — ghi rõ số hiệu để khi trộn thứ tự phương án vẫn chuẩn xác, tránh viết "Tất cả các ý trên").
    - CHỈ CÓ DUY NHẤT 1 phương án tổ hợp đúng để thí sinh tô 1 ô A/B/C/D trên phiếu OMR: ghi rõ trong 'correctAnswerId' (ví dụ: "opt-a") và 'correctAnswerIds': ["opt-a"].
    """
    elif q_type == "MATCHING":
        match_omr_rule = (
            "- HÌNH THỨC TÔ OMR (A, B, C, D): Kèm thêm trường 'options' gồm ĐÚNG 4 phương án tổ hợp ghép đúng A, B, C, D (ví dụ A: \"1-a, 2-b, 3-c, 4-d\", B: \"1-b, 2-a, 3-d, 4-c\", ...) và chỉ rõ 1 'correctAnswerId' khớp với 'matchingPairs'!"
            if answer_mode == "MCQ_OMR"
            else "- KHÔNG tạo các phương án A, B, C, D (thí sinh nối hoặc ghi cặp ghép trực tiếp trên đề giấy)."
        )
        type_spec = f"""
    LOẠI CÂU HỎI: GHÉP ĐÔI / NỐI CỘT TƯƠNG ỨNG (CỘT A - CỘT B).
    - Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi ghép đôi.
    - Mỗi câu hỏi gồm đề dẫn ('question') và trường 'matchingPairs' chứa 4 cặp tương ứng:
      [{{"id": "pair-1", "leftText": "Nội dung cột A1", "rightText": "Đáp án đúng cột B1"}}, ...].
    {match_omr_rule}
    """
    elif q_type == "ESSAY":
        s_p1 = round(sec_score * 0.4, 2)
        s_p2 = round(sec_score * 0.4, 2)
        s_p3 = round(max(0.1, sec_score - s_p1 - s_p2), 2)
        type_spec = f"""
    LOẠI CÂU HỎI: TỰ LUẬN / BÀI TẬP TRÌNH BÀY LỜI GIẢI CHI TIẾT (+ THANG ĐIỂM RUBRIC).
    - Bạn PHẢI sinh CHÍNH XÁC {count} bài tập / câu hỏi tự luận (thang điểm mỗi câu: {sec_score} điểm).
    - BẮT BUỘC dùng đúng schema JSON sau cho MỖI phần tử trong "questions" (KHÔNG tạo "options" hay "correct_answer_id"):
      {{
        "source_chunk_id": "ID chunk",
        "bloom_level": "Thông hiểu" | "Vận dụng" | "Phân tích",
        "question": "Đề bài tự luận đầy đủ dữ kiện",
        "sampleAnswer": "Lời giải mẫu chi tiết từng bước (BẮT BUỘC có)",
        "essayRubric": [
          {{"id": "rb-1", "step": "Bước/Ý 1", "score": {s_p1}}},
          {{"id": "rb-2", "step": "Bước/Ý 2", "score": {s_p2}}},
          {{"id": "rb-3", "step": "Kết luận chuẩn xác", "score": {s_p3}}}
        ],
        "explanation": "Tóm tắt phương pháp giải & lưu ý chấm bài"
      }}
    """
    else:
        type_spec = f"""
    LOẠI CÂU HỎI: TRẮC NGHIỆM ĐƠN (CHÍNH XÁC 4 LỰA CHỌN A, B, C, D — CHỌN 1 ĐÁP ÁN ĐÚNG).
    - Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi.
    - Mỗi câu hỏi BẮT BUỘC gồm ĐÚNG 4 phương án A, B, C, D ('options' có chính xác 4 phần tử opt-a, opt-b, opt-c, opt-d — TUYỆT ĐỐI KHÔNG tạo Phương án E/F), 1 'correctAnswerId', VÀ 1 'explanation' là LỜI GIẢI CHI TIẾT TỪNG BƯỚC (không viết chung chung "theo tài liệu").
    """

    sec_ratios = (
        extract_bloom_ratios(sec.get("bloomDistribution") or sec.get("bloom_distribution"))
        or default_ratios
    )
    sec_bloom_counts = allocate_bloom_counts(count, sec_ratios)
    bloom_parts_desc = []
    zero_bloom_labels = []
    for _bk, _bl in [
        ("nhanBiet", "Nhận biết"),
        ("thongHieu", "Thông hiểu"),
        ("vanDung", "Vận dụng"),
        ("phanTich", "Phân tích"),
    ]:
        if sec_bloom_counts[_bk] > 0:
            bloom_parts_desc.append(f"- {_bl}: {sec_bloom_counts[_bk]} câu")
        else:
            zero_bloom_labels.append(_bl)
    if zero_bloom_labels:
        bloom_parts_desc.append(f"- TUYỆT ĐỐI KHÔNG sinh câu mức: {', '.join(zero_bloom_labels)} (0 câu).")
    sec_bloom_spec = "\n".join(bloom_parts_desc) if bloom_parts_desc else f"- Phân bổ hợp lý cho {count} câu"

    def _build_sec_prompt(batch_count: int, batch_bloom_spec: str, ctx_override: Optional[str] = None) -> str:
        return f"""
    NGỮ CẢNH HỌC LIỆU TỪ TÀI LIỆU '{textbook_name}':
    {ctx_override or sec_context_window}
    {images_prompt_desc}
    {guidance_text}

    PHẦN THI ĐANG THIẾT KẾ: "{sec_title}"
    HƯỚNG DẪN / DẶN DÒ: "{sec_instruction}"
    {type_spec}

    YÊU CẦU MỨC ĐỘ NHẬN THỨC BLOOM CHO PHẦN NÀY:
    {batch_bloom_spec}
    (Gán đúng trường "bloom_level": "Nhận biết" | "Thông hiểu" | "Vận dụng" | "Phân tích" tương ứng cho mỗi câu).

    YÊU CẦU SỐ LƯỢNG NGHIÊM NGẶT:
    - Bạn BẮT BUỘC phải sinh CHÍNH XÁC đúng {batch_count} câu hỏi cho lượt này.
    - TUYỆT ĐỐI KHÔNG sinh thừa và KHÔNG sinh thiếu.
    - Định dạng JSON trả về: {{"questions": [...]}}
    - Sử dụng công thức LaTeX ($...$) nếu có công thức Toán, Lý, Hóa.
    {lang_reminder}
    """
    return type_spec, sec_bloom_spec, sec_ratios, sec_bloom_counts, _build_sec_prompt
