# -*- coding: utf-8 -*-
"""QuestionGenerator deterministic blueprint fallback section generator mixin."""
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

class _GeneratorFallbackMixin:
    def _generate_blueprint_fallback_section(
        self,
        q_type: str,
        count: int,
        sec_id: str,
        sec_title: str,
        sec_passage: Optional[Dict[str, Any]],
        chunks: List[Dict[str, Any]],
        textbook_name: str,
        chapter_name: str,
        cloze_mode: bool = False,
        answer_mode: Optional[str] = None,
        exam_standard: Optional[str] = "UNIVERSITY_ABCD",
    ) -> List[Dict[str, Any]]:
        eff_mode = self._resolve_section_answer_mode(q_type, answer_mode, exam_standard)
        results = []
        snippets = []
        for c in chunks:
            txt = (c.get("text") or c.get("text_snippet") or "").strip()
            for s in txt.split("\n"):
                s = s.strip()
                if len(s) > 30 and not s.startswith("#") and not re.search(r"\.{4,}", s):
                    snippets.append(s)
        if not snippets:
            snippets = [
                f"Kiến thức cốt lõi và phương pháp ứng dụng trong học phần {textbook_name}.",
                f"Nguyên lý vận hành và mô hình đánh giá theo chuẩn chương trình đào tạo.",
                f"Đặc tính kỹ thuật và giải pháp tối ưu hóa các thông số bài toán.",
                f"Quy trình thực nghiệm và kiểm soát sai số trong khảo sát học thuật."
            ]

        if q_type == "TRUE_FALSE_GROUP":
            for i in range(count):
                base_s = snippets[(i * 4) % len(snippets)]
                s1 = snippets[(i * 4 + 1) % len(snippets)]
                s2 = snippets[(i * 4 + 2) % len(snippets)]
                s3 = snippets[(i * 4 + 3) % len(snippets)]
                tf_item: Dict[str, Any] = {
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": f"Xét các nhận định chuyên môn liên quan đến nội dung '{chapter_name}': {base_s[:100]}...",
                    "questionType": "TRUE_FALSE_GROUP",
                    "answerMode": eff_mode,
                    "bloomLevel": "Thông hiểu",
                    "statements": [
                        {"id": f"stmt-a-{i}", "label": "a", "text": f"Nhận định 1: {base_s[:120]}.", "isCorrect": True, "explanation": "Phù hợp với nội dung chuẩn của tài liệu."},
                        {"id": f"stmt-b-{i}", "label": "b", "text": f"Nhận định 2: {s1[:100]} là hoàn toàn không thể xảy ra.", "isCorrect": False, "explanation": "Khẳng định này sai lệch so với nguyên lý thực nghiệm."},
                        {"id": f"stmt-c-{i}", "label": "c", "text": f"Nhận định 3: {s2[:120]}.", "isCorrect": True, "explanation": "Nội dung này được định nghĩa chuẩn xác trong giáo trình."},
                        {"id": f"stmt-d-{i}", "label": "d", "text": f"Nhận định 4: Không có mối tương quan giữa các biến số trong {s3[:100]}.", "isCorrect": False, "explanation": "Nhận định mâu thuẫn với quy luật tương quan."}
                    ],
                    "explanation": f"Tổng hợp đối soát 4 nhận định học thuật về {chapter_name}.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                }
                if eff_mode == "MCQ_OMR":
                    tf_item["options"] = [
                        {"id": "opt-a", "label": "A", "text": "a-Đ, b-S, c-Đ, d-S"},
                        {"id": "opt-b", "label": "B", "text": "a-Đ, b-Đ, c-S, d-S"},
                        {"id": "opt-c", "label": "C", "text": "a-S, b-Đ, c-Đ, d-S"},
                        {"id": "opt-d", "label": "D", "text": "a-S, b-S, c-Đ, d-Đ"},
                    ]
                    tf_item["correctAnswerId"] = "opt-a"
                results.append(tf_item)
        elif q_type == "GROUP_PASSAGE":
            if cloze_mode:
                blanks_str = ", ".join([f"({idx+1}) ______" for idx in range(count)])
                p_content = (
                    sec_passage.get("content")
                    if sec_passage and sec_passage.get("content")
                    else f"Trong học phần {textbook_name} ({chapter_name}), nội dung trọng tâm bao gồm {blanks_str} để đảm bảo độ chính xác khoa học và tính nhất quán thực tiễn."
                )
                p_title = (
                    sec_passage.get("title")
                    if sec_passage and sec_passage.get("title")
                    else f"Đoạn văn đục lỗ (Cloze Test) — {textbook_name}"
                )
                p_data = {"id": f"pass-{sec_id}", "title": p_title, "content": p_content, "isCloze": True}
            else:
                p_content = sec_passage.get("content") if sec_passage and sec_passage.get("content") else (" ".join(snippets[:4])[:400] or "Nội dung bài đọc học thuật phân tích chuyên sâu.")
                p_title = sec_passage.get("title") if sec_passage and sec_passage.get("title") else f"Ngữ cảnh tình huống môn {textbook_name}"
                p_data = {"id": f"pass-{sec_id}", "title": p_title, "content": p_content, "isCloze": False}
            for i in range(count):
                focus_s = snippets[(i + 1) % len(snippets)]
                if eff_mode == "WRITTEN":
                    q_stem = (
                        f"Điền từ/cụm từ phù hợp vào chỗ trống ({i+1}) trong đoạn văn trên:"
                        if cloze_mode
                        else f"Dựa vào bài đọc trên, hãy trả lời ngắn gọn về nội dung '{focus_s[:60]}...':"
                    )
                    results.append({
                        "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                        "question": q_stem,
                        "questionType": "GROUP_PASSAGE",
                        "answerMode": "WRITTEN",
                        "passageData": p_data,
                        "bloomLevel": "Vận dụng",
                        "options": [],
                        "shortAnswer": f"Đáp án điền chỗ trống ({i+1})",
                        "sampleAnswer": f"Căn cứ nội dung '{focus_s[:80]}' trong đoạn văn.",
                        "explanation": f"Căn cứ trực tiếp vào đoạn văn bản học liệu của phần {sec_title}.",
                        "sectionId": sec_id,
                        "sectionTitle": sec_title
                    })
                else:
                    q_stem = (
                        f"Chọn phương án đúng nhất điền vào chỗ trống ({i+1}) trong đoạn văn trên:"
                        if cloze_mode
                        else f"Dựa vào đoạn văn bản trên, kết luận nào sau đây giải thích đúng nhất về '{focus_s[:60]}...'?"
                    )
                    results.append({
                        "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                        "question": q_stem,
                        "questionType": "GROUP_PASSAGE",
                        "answerMode": "MCQ_OMR",
                        "passageData": p_data,
                        "bloomLevel": "Vận dụng",
                        "options": [
                            {"id": "opt-a", "label": "A", "text": f"Phù hợp với cơ chế: {focus_s[:80]}."},
                            {"id": "opt-b", "label": "B", "text": "Mâu thuẫn với nội dung được trình bày trong bài đọc."},
                            {"id": "opt-c", "label": "C", "text": "Chỉ xảy ra khi loại trừ toàn bộ các yếu tố môi trường."},
                            {"id": "opt-d", "label": "D", "text": "Không xác định được theo dữ liệu bài viết."}
                        ],
                        "correctAnswerId": "opt-a",
                        "explanation": f"Căn cứ trực tiếp vào đoạn văn bản học liệu của phần {sec_title}.",
                        "sectionId": sec_id,
                        "sectionTitle": sec_title
                    })
        elif q_type == "MATCHING":
            for i in range(count):
                s1 = snippets[(i * 4) % len(snippets)]
                s2 = snippets[(i * 4 + 1) % len(snippets)]
                s3 = snippets[(i * 4 + 2) % len(snippets)]
                s4 = snippets[(i * 4 + 3) % len(snippets)]
                m_item: Dict[str, Any] = {
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": f"Ghép mỗi khái niệm/thuật ngữ ở Cột A với nội dung tương ứng ở Cột B ({chapter_name}):",
                    "questionType": "MATCHING",
                    "answerMode": eff_mode,
                    "bloomLevel": "Thông hiểu",
                    "matchingPairs": [
                        {"id": f"pair-1-{i}", "leftText": f"Nội dung A1: {s1[:45]}", "rightText": f"Giải thích tương ứng ({textbook_name}) 1"},
                        {"id": f"pair-2-{i}", "leftText": f"Nội dung A2: {s2[:45]}", "rightText": f"Giải thích tương ứng ({textbook_name}) 2"},
                        {"id": f"pair-3-{i}", "leftText": f"Nội dung A3: {s3[:45]}", "rightText": f"Giải thích tương ứng ({textbook_name}) 3"},
                        {"id": f"pair-4-{i}", "leftText": f"Nội dung A4: {s4[:45]}", "rightText": f"Giải thích tương ứng ({textbook_name}) 4"},
                    ],
                    "explanation": f"Đối chiếu chính xác các cặp kiến thức trong {chapter_name}.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                }
                if eff_mode == "MCQ_OMR":
                    m_item["options"] = [
                        {"id": "opt-a", "label": "A", "text": "1-A, 2-B, 3-C, 4-D"},
                        {"id": "opt-b", "label": "B", "text": "1-B, 2-A, 3-D, 4-C"},
                        {"id": "opt-c", "label": "C", "text": "1-C, 2-D, 3-A, 4-B"},
                        {"id": "opt-d", "label": "D", "text": "1-D, 2-C, 3-B, 4-A"},
                    ]
                    m_item["correctAnswerId"] = "opt-a"
                results.append(m_item)
        elif q_type == "ESSAY":
            for i in range(count):
                s = snippets[i % len(snippets)]
                results.append({
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": f"Trình bày lời giải chi tiết và phân tích chuyên sâu vấn đề trong {chapter_name} dựa trên nội dung: '{s[:110]}...'",
                    "questionType": "ESSAY",
                    "bloomLevel": "Phân tích",
                    "sampleAnswer": f"Bước 1: Nêu cơ sở lý thuyết về {s[:70]}.\nBước 2: Thiết lập biểu thức/quy trình phân tích.\nBước 3: Kết luận và đánh giá ứng dụng thực tiễn.",
                    "essayRubric": [
                        {"id": f"rb-1-{i}", "step": "Xác định đúng giả thiết & cơ sở lý thuyết", "score": 0.5},
                        {"id": f"rb-2-{i}", "step": "Trình bày các bước lập luận/tính toán chính xác", "score": 1.0},
                        {"id": f"rb-3-{i}", "step": "Kết luận chuẩn xác & liên hệ thực tế", "score": 0.5},
                    ],
                    "explanation": f"Chấm điểm theo các bước Rubric chuẩn của phần {sec_title}.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                })
        elif q_type == "SHORT_ANSWER":
            for i in range(count):
                s = snippets[i % len(snippets)]
                if eff_mode == "MCQ_OMR":
                    results.append({
                        "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                        "question": f"Chọn đáp án điền vào chỗ trống / trả lời ngắn cho phát biểu: '{s[:110]}...'?",
                        "questionType": "SHORT_ANSWER",
                        "answerMode": "MCQ_OMR",
                        "bloomLevel": "Vận dụng",
                        "options": [
                            {"id": "opt-a", "label": "A", "text": f"Phương án chính xác theo {chapter_name}"},
                            {"id": "opt-b", "label": "B", "text": "Phương án nhiễu tương cận 1"},
                            {"id": "opt-c", "label": "C", "text": "Phương án nhiễu tương cận 2"},
                            {"id": "opt-d", "label": "D", "text": "Phương án nhiễu tương cận 3"},
                        ],
                        "correctAnswerId": "opt-a",
                        "explanation": f"Căn cứ theo định nghĩa và công thức quy chuẩn trong {chapter_name}.",
                        "sectionId": sec_id,
                        "sectionTitle": sec_title
                    })
                else:
                    results.append({
                        "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                        "question": f"Hãy nêu tên thuật ngữ hoặc giá trị định lượng tương ứng trong phát biểu: '{s[:120]}...'?",
                        "questionType": "SHORT_ANSWER",
                        "answerMode": eff_mode,
                        "bloomLevel": "Vận dụng",
                        "shortAnswer": f"{10 * (i + 1)}" if eff_mode == "OMR_2025" else f"Thuật ngữ {i+1}",
                        "explanation": f"Căn cứ theo định nghĩa và công thức quy chuẩn trong {chapter_name}.",
                        "sectionId": sec_id,
                        "sectionTitle": sec_title
                    })
        elif q_type == "MULTIPLE_RESPONSE":
            for i in range(count):
                s1 = snippets[i % len(snippets)]
                s2 = snippets[(i+1) % len(snippets)]
                mr_item: Dict[str, Any] = {
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": (
                        f"Cho các nhận định sau về {chapter_name}:\n"
                        f"(1) {s1[:85]}.\n"
                        f"(2) {s2[:85]}.\n"
                        f"(3) Hệ thống luôn đạt hiệu suất 100% không tiêu hao năng lượng.\n"
                        f"(4) Không phụ thuộc vào bất kỳ tham số đầu vào nào.\n"
                        f"Những nhận định nào là ĐÚNG?"
                    ),
                    "questionType": "MULTIPLE_RESPONSE",
                    "answerMode": eff_mode,
                    "bloomLevel": "Thông hiểu",
                    "explanation": "Nhận định (1) và (2) đúng với cơ sở lý thuyết trong giáo trình; (3) và (4) sai.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                }
                if eff_mode == "WRITTEN":
                    mr_item["sampleAnswer"] = "Các nhận định đúng là (1) và (2) vì phù hợp trực tiếp với tài liệu giáo trình."
                else:
                    mr_item["options"] = [
                        {"id": "opt-a", "label": "A", "text": "(1) và (2)"},
                        {"id": "opt-b", "label": "B", "text": "(2) và (3)"},
                        {"id": "opt-c", "label": "C", "text": "(1), (3) và (4)"},
                        {"id": "opt-d", "label": "D", "text": "Cả (1), (2), (3) và (4)"}
                    ]
                    mr_item["correctAnswerIds"] = ["opt-a"]
                    mr_item["correctAnswerId"] = "opt-a"
                results.append(mr_item)
        else:
            for i in range(count):
                s = snippets[i % len(snippets)]
                results.append({
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": f"Theo giáo trình '{textbook_name}', phát biểu nào sau đây là chính xác về '{s[:60]}...'?",
                    "questionType": "SINGLE_CHOICE",
                    "bloomLevel": "Nhận biết",
                    "options": [
                        {"id": "opt-a", "label": "A", "text": f"{s[:90]}."},
                        {"id": "opt-b", "label": "B", "text": "Khái niệm này chỉ có giá trị tham khảo lịch sử, hiện đã bỏ."},
                        {"id": "opt-c", "label": "C", "text": "Hoàn toàn trái ngược với định lý cơ bản."},
                        {"id": "opt-d", "label": "D", "text": "Không xác định được trong miền giá trị thực tế."}
                    ],
                    "correctAnswerId": "opt-a",
                    "explanation": f"Căn cứ trang nội dung của chương {chapter_name}.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                })
        for item in results:
            item["isFallback"] = True
            item["is_fallback"] = True
            item["needsReview"] = True
            item["needs_review"] = True
            item["criticStatus"] = "fallback_warning"
            item["critic_status"] = "fallback_warning"
            item["criticNote"] = "Phần này dùng mẫu dự phòng vì AI gặp lỗi kết nối/quota — Cần giảng viên biên tập hoặc sinh lại."
            item["critic_note"] = item["criticNote"]
            item["confidenceScore"] = 0
            item["confidence_score"] = 0
        return results
