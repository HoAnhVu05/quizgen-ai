# -*- coding: utf-8 -*-
"""FPDF2 fallback exam PDF exporter."""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional
from fpdf import FPDF

from .blueprint_helpers import (
    clean_latex_to_text,
    compute_section_aware_numbers,
    detect_exam_language,
    extract_matching_display,
    format_tf_option_text_for_lang,
    get_part_aware_question_number,
    get_question_type,
    has_machine_scorable_omr,
    normalize_section_header,
    partition_exam_questions,
    resolve_answer_key_and_explanation,
    resolve_answer_mode,
    resolve_essay_line_config,
    resolve_image_layout,
    resolve_image_offset,
    resolve_section_title,
)
from .pdf_fpdf_omr import _FPDFOMRMixin
from .pdf_rl_common import _resolve_image_stream


class FPDFExamExporter(_FPDFOMRMixin):
    @classmethod
    def generate_pdf(
        cls,
        exam_title: str,
        subject: str,
        exam_code: str,
        questions: List[Dict[str, Any]],
        university: str,
        faculty: str,
        duration_minutes: int = 60,
        include_answer_key: bool = True,
        include_explanation: bool = False,
        include_omr_sheet: bool = False,
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        exam_language: Optional[str] = None,
        paper_meta: Optional[Dict[str, Any]] = None,
    ) -> bytes:
        exam_lang = detect_exam_language(questions, subject, exam_title, explicit_lang=exam_language)
        is_en = exam_lang == "en"
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_margins(left=18, top=18, right=18)
        pdf.add_page()

        font_name = cls._setup_fonts(pdf)

        cls._set_font_safe(pdf, font_name, "B", 10)
        pdf.cell(90, 5, cls._sanitize_text(university.upper(), font_name), ln=0, align="L")
        pdf.cell(85, 5, cls._sanitize_text("EXAMINATION PAPER" if is_en else "ĐỀ THI KẾT THÚC HỌC PHẦN", font_name), ln=1, align="R")

        cls._set_font_safe(pdf, font_name, "", 9)
        pdf.cell(90, 5, cls._sanitize_text(faculty.upper(), font_name), ln=0, align="L")
        pdf.cell(85, 5, cls._sanitize_text(f"{'Subject' if is_en else 'Môn thi'}: {subject}", font_name), ln=1, align="R")

        pdf.cell(90, 5, "--------------------------------", ln=0, align="L")
        cls._set_font_safe(pdf, font_name, "B", 9)
        pdf.cell(85, 5, cls._sanitize_text(f"{'Code' if is_en else 'Mã đề'}: {exam_code} | {'Time' if is_en else 'Thời gian'}: {duration_minutes} {'mins' if is_en else 'phút'}", font_name), ln=1, align="R")

        cls._set_font_safe(pdf, font_name, "I", 8)
        pdf.cell(175, 4, cls._sanitize_text("(No reference materials permitted)" if is_en else "(Thí sinh không được sử dụng tài liệu)", font_name), ln=1, align="R")
        pdf.ln(4)

        cls._set_font_safe(pdf, font_name, "B", 13)
        pdf.cell(175, 8, cls._sanitize_text(exam_title.upper(), font_name), ln=1, align="C")
        pdf.line(18, pdf.get_y(), 193, pdf.get_y())
        pdf.ln(5)

        omr_qs, _, ordered_qs, has_mixed_parts, has_omr_2025 = partition_exam_questions(questions, exam_standard)
        omr_count = len(omr_qs)
        answer_keys = []
        MAX_W_MM = 135.0
        MAX_H_MM = 72.0
        last_passage_id = None
        last_section_title = None
        printed_part_i = False
        printed_part_ii = False
        section_nums = compute_section_aware_numbers(
            ordered_qs,
            exam_standard=exam_standard,
            has_mixed_parts=has_mixed_parts,
            exam_lang=exam_lang,
            part_numbering_mode=part_numbering_mode,
        )

        for idx, q in enumerate(ordered_qs, 1):
            q_type = get_question_type(q)
            q_mode = resolve_answer_mode(q, exam_standard)
            is_written = q_mode == "WRITTEN"
            display_num = idx if part_numbering_mode == "continuous" else section_nums[idx - 1]

            if has_mixed_parts and not is_written and not printed_part_i:
                printed_part_i = True
                cls._set_font_safe(pdf, font_name, "B", 11)
                pdf.ln(2)
                p1_hdr = f"PART I: OBJECTIVE MULTIPLE CHOICE ({'2025 STANDARD' if has_omr_2025 else 'OMR A-B-C-D'})" if is_en else f"PHẦN I: TRẮC NGHIỆM KHÁCH QUAN ({'CHUẨN 2025' if has_omr_2025 else 'TÔ OMR A-B-C-D'})"
                pdf.multi_cell(175, 6, cls._sanitize_text(p1_hdr, font_name))
                last_section_title = None
            elif has_mixed_parts and is_written and not printed_part_ii:
                printed_part_ii = True
                cls._set_font_safe(pdf, font_name, "B", 11)
                pdf.ln(3)
                pdf.multi_cell(175, 6, cls._sanitize_text("PART II: WRITTEN & CONSTRUCTED RESPONSE" if is_en else "PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY", font_name))
                last_section_title = None

            sec_title = normalize_section_header(resolve_section_title(q), has_mixed_parts, exam_lang)
            if sec_title and sec_title != last_section_title:
                last_section_title = sec_title
                cls._set_font_safe(pdf, font_name, "B", 10.5)
                pdf.ln(2)
                pdf.multi_cell(175, 6, cls._sanitize_text(sec_title.upper(), font_name))
                pdf.line(18, pdf.get_y(), 193, pdf.get_y())
                pdf.ln(2)

            passage_data = q.get("passageData") or q.get("passage_data")
            if passage_data:
                p_id = passage_data.get("id") or passage_data.get("title")
                if p_id != last_passage_id:
                    last_passage_id = p_id
                    pas_def = "SHARED PASSAGE" if is_en else "BÀI ĐỌC DÙNG CHUNG"
                    p_title = passage_data.get("title", pas_def)
                    p_content = passage_data.get("content", "")
                    cls._set_font_safe(pdf, font_name, "B", 9.5)
                    pdf.set_fill_color(248, 250, 252)
                    pdf.multi_cell(175, 5, cls._sanitize_text(f"{pas_def}: {p_title}", font_name), border=1, fill=True)
                    cls._set_font_safe(pdf, font_name, "I", 9)
                    pdf.multi_cell(175, 4.5, cls._sanitize_text(p_content, font_name), border=1, fill=True)
                    pdf.ln(3)

            q_text = q.get("question") or q.get("question_text") or ""
            options = q.get("options", [])
            statements = q.get("statements") or []
            correct_id = q.get("correct_answer_id") or q.get("correctAnswerId")

            cls._set_font_safe(pdf, font_name, "B", 10)
            pdf.write(5, cls._sanitize_text(f"Question {display_num}: " if is_en else f"Câu {display_num}: ", font_name))
            cls._set_font_safe(pdf, font_name, "", 10)
            pdf.write(5, cls._sanitize_text(q_text, font_name))
            pdf.ln(6)

            # Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi (FPDF2)
            img_ref = (
                q.get("imageUrl") or
                q.get("image_url") or
                q.get("imagePath") or
                q.get("image_path") or
                q.get("diagramUrl") or
                q.get("diagram_url") or
                q.get("image") or
                q.get("figureUrl") or
                q.get("figure_url")
            )
            if img_ref:
                res = _resolve_image_stream(img_ref)
                if res:
                    stream, orig_w, orig_h = res
                    width_pct, align_str = resolve_image_layout(q)
                    offset_pct = resolve_image_offset(q)
                    target_w_mm = 174.0 * (width_pct / 100.0)
                    max_h_mm = 90.0 if width_pct >= 80 else MAX_H_MM
                    aspect = orig_h / max(orig_w, 1.0)
                    calc_w = target_w_mm
                    calc_h = calc_w * aspect
                    if calc_h > max_h_mm:
                        calc_h = max_h_mm
                        calc_w = calc_h / aspect

                    # Kiểm tra ngắt trang nếu hình tràn mép dưới A4
                    if pdf.get_y() + calc_h > 275:
                        pdf.add_page()

                    img_x = 18.0 + max(0.0, (174.0 - calc_w) * (offset_pct / 100.0))
                    cap_align = "L" if offset_pct <= 20 else ("R" if offset_pct >= 80 else "C")

                    try:
                        pdf.image(stream, x=img_x, y=pdf.get_y(), w=calc_w, h=calc_h)
                        pdf.set_y(pdf.get_y() + calc_h + 2)

                        caption = (
                            q.get("imageCaption") or
                            q.get("image_caption") or
                            q.get("caption") or
                            q.get("diagramCaption") or
                            q.get("diagram_caption") or
                            ""
                        )
                        if caption:
                            cls._set_font_safe(pdf, font_name, "I", 8.5)
                            pdf.cell(175, 4, cls._sanitize_text(f"({caption})", font_name), ln=1, align=cap_align)
                            pdf.ln(2)
                    except Exception:
                        pass

            if q_type == "TRUE_FALSE_GROUP" or statements:
                for stmt in statements:
                    s_label = stmt.get("label", "")
                    s_text = stmt.get("text", "")
                    pdf.set_x(25)
                    cls._set_font_safe(pdf, font_name, "", 9.5)
                    if q_mode == "WRITTEN":
                        suffix = f"{s_label}) {s_text}   [  ] True  [  ] False" if is_en else f"{s_label}) {s_text}   [  ] Đúng  [  ] Sai"
                    else:
                        suffix = f"{s_label}) [ {'T / F' if is_en else 'Đ / S'} ]  {s_text}"
                    pdf.cell(165, 5, cls._sanitize_text(suffix, font_name), ln=1)
            if q_type == "MATCHING":
                left_lines, right_lines, _ = extract_matching_display(q)
                cls._set_font_safe(pdf, font_name, "", 9)
                for r_i in range(max(len(left_lines), len(right_lines))):
                    l_t = left_lines[r_i] if r_i < len(left_lines) else ""
                    r_t = right_lines[r_i] if r_i < len(right_lines) else ""
                    pdf.set_x(22)
                    pdf.multi_cell(170, 5, cls._sanitize_text(f"{l_t}   |   {r_t}", font_name))
            if (q_type in ("SHORT_ANSWER", "GROUP_PASSAGE")) and q_mode != "MCQ_OMR":
                pdf.set_x(25)
                cls._set_font_safe(pdf, font_name, "", 9.5)
                pdf.cell(165, 6, cls._sanitize_text("Answer: _______________________________" if is_en else "Đáp án: _______________________________", font_name), ln=1)
            elif q_type == "ESSAY" or (q_type == "MULTIPLE_RESPONSE" and q_mode == "WRITTEN"):
                cls._set_font_safe(pdf, font_name, "", 9)
                for _ in range(4):
                    pdf.set_x(22)
                    pdf.cell(170, 5, "................................................................................", ln=1)
            elif q_mode == "MCQ_OMR":
                for opt in options:
                    opt_label = opt.get("label", "A")
                    opt_text = format_tf_option_text_for_lang(str(opt.get("text", "")), exam_lang)
                    pdf.set_x(25)
                    cls._set_font_safe(pdf, font_name, "", 9.5)
                    pdf.cell(165, 5, cls._sanitize_text(f"{opt_label}. {opt_text}", font_name), ln=1)

            correct_label, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)

            pdf.ln(3)

            answer_keys.append({
                "idx": display_num,
                "part_prefix": ("P2-" if is_en else "TL-") if (has_mixed_parts and is_written and part_numbering_mode == "restart") else "",
                "label": correct_label,
                "explanation": full_exp
            })

        if include_answer_key and answer_keys:
            pdf.add_page()
            cls._set_font_safe(pdf, font_name, "B", 13)
            pdf.cell(175, 8, cls._sanitize_text(f"ANSWER KEY - TEST CODE {exam_code}" if is_en else f"BẢNG ĐÁP ÁN CHUẨN - MÃ ĐỀ {exam_code}", font_name), ln=1, align="C")
            pdf.ln(4)

            col_width = 35
            cls._set_font_safe(pdf, font_name, "B", 9)
            pdf.set_fill_color(230, 235, 245)
            for _ in range(5):
                pdf.cell(col_width, 7, cls._sanitize_text("Q - Key" if is_en else "Câu - ĐA", font_name), border=1, align="C", fill=True)
            pdf.ln(7)

            cls._set_font_safe(pdf, font_name, "", 9)
            for i in range(0, len(answer_keys), 5):
                chunk = answer_keys[i:i+5]
                for item in chunk:
                    q_word = "Q" if is_en else "Câu "
                    text_cell = cls._sanitize_text(f"{item.get('part_prefix', '')}{q_word}{item['idx']}: {item['label']}", font_name)
                    pdf.cell(col_width, 6, text_cell, border=1, align="C")
                if len(chunk) < 5:
                    for _ in range(5 - len(chunk)):
                        pdf.cell(col_width, 6, "", border=1)
                pdf.ln(6)

            if include_explanation:
                pdf.ln(8)
                cls._set_font_safe(pdf, font_name, "B", 11)
                pdf.cell(175, 6, cls._sanitize_text("DETAILED EXPLANATIONS" if is_en else "HƯỚNG DẪN GIẢI CHI TIẾT", font_name), ln=1)
                cls._set_font_safe(pdf, font_name, "", 9)
                for item in answer_keys:
                    if item.get("explanation"):
                        exp_hdr = (
                            f"{item.get('part_prefix', '')}Question {item['idx']} (Answer {item['label']}):"
                            if is_en
                            else f"{item.get('part_prefix', '')}Câu {item['idx']} (Đáp án {item['label']}):"
                        )
                        exp_str = cls._sanitize_text(f"{exp_hdr} {item['explanation']}", font_name)
                        pdf.multi_cell(175, 5, exp_str)
                        pdf.ln(2)

        if include_omr_sheet and has_machine_scorable_omr(ordered_qs, exam_standard):
            cls.draw_omr_50_sheet(pdf, font_name, university, faculty, subject, exam_code)

        out = pdf.output()
        if isinstance(out, (bytes, bytearray)):
            return bytes(out)
        return str(out).encode("latin-1")


# ==============================================================================
# MAIN FACADE: PDFExamExporter (DUAL-ENGINE ORCHESTRATOR)
