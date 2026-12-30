# -*- coding: utf-8 -*-
"""Word exporter question rendering helper."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

from .blueprint_helpers import (
    extract_matching_display,
    format_tf_option_text_for_lang,
    get_question_type,
    normalize_section_header,
    resolve_answer_key_and_explanation,
    resolve_answer_mode,
    resolve_essay_line_config,
    resolve_section_title,
    should_use_two_col_options,
)
from .omml_helper import add_formatted_math_runs


def _append_dotted_lines(doc: Document, line_cnt: int, spacing_mode: str, width_pct: int, tab_align: Any, tab_leader: Any) -> None:
    """Append dotted answer lines for essay/short-answer written questions."""
    tab_pos_in = 0.25 + 6.82 * (width_pct / 100.0)
    gap_pt = 1 if spacing_mode == "compact" else (8 if spacing_mode == "wide" else 3)
    dot_len = max(30, int(122 * (width_pct / 100.0)))
    for _ in range(line_cnt):
        p_line = doc.add_paragraph()
        p_line.paragraph_format.left_indent = Inches(0.25)
        p_line.paragraph_format.space_before, p_line.paragraph_format.space_after = Pt(0), Pt(gap_pt)
        if tab_align is not None and tab_leader is not None:
            p_line.paragraph_format.tab_stops.add_tab_stop(Inches(max(2.2, tab_pos_in)), tab_align.RIGHT, tab_leader.DOTS)
            p_line.add_run("........\t")
        else:
            p_line.add_run("." * dot_len)


def append_word_questions(
    cls: Any, doc: Document, ordered_qs: List[Dict[str, Any]], *,
    section_nums: List[int], exam_standard: Optional[str], exam_lang: str, is_en: bool,
    part_numbering_mode: str, preserve_order: bool, separate_sheets: bool, show_points: bool,
    has_mixed_parts: bool, has_omr_2025: bool, omr_count: int, university: str, faculty: str,
    subject: str, exam_title: str, exam_code: str, duration_minutes: int,
    custom_stu_name: str, custom_stu_id: str, custom_code_lbl: str, custom_footer: str,
    custom_p1: str, custom_p2: str, WD_TAB_ALIGNMENT: Any, WD_TAB_LEADER: Any,
) -> List[Dict[str, Any]]:
    """Append all formatted questions + end marker to doc and return answer_keys."""
    answer_keys: List[Dict[str, Any]] = []
    last_passage_id = None
    last_section_title = None
    printed_part_i = False
    printed_part_ii = False
    for idx, q in enumerate(ordered_qs, 1):
        q_type = get_question_type(q)
        q_mode = resolve_answer_mode(q, exam_standard)
        is_written = q_mode == "WRITTEN"
        display_num = idx if part_numbering_mode == "continuous" else section_nums[idx - 1]

        if has_mixed_parts and not preserve_order and not is_written and not printed_part_i:
            printed_part_i = True
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
            b_tbl = doc.add_table(rows=1, cols=1)
            b_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            b_tbl.autofit = False
            b_cell = b_tbl.rows[0].cells[0]
            b_cell.width = Inches(7.0)
            cls._set_cell_background(b_cell, "EFF6FF")
            cls._set_table_outer_box(b_tbl, border_hex="1E40AF", sz="10")
            cls._set_cell_margins(b_cell, top=80, bottom=80, left=140, right=140)
            p_part = b_cell.paragraphs[0]
            p_part.paragraph_format.space_before = Pt(0)
            p_part.paragraph_format.space_after = Pt(0)
            part_i_txt = custom_p1 or (
                f"PART I: OBJECTIVE MULTIPLE CHOICE ({'2025 STANDARD' if has_omr_2025 else 'OMR SHEET A–B–C–D'})"
                if is_en
                else f"PHẦN I: TRẮC NGHIỆM KHÁCH QUAN ({'CHUẨN BỘ GD&ĐT 2025' if has_omr_2025 else 'TÔ PHIẾU OMR A–B–C–D'})"
            )
            r_part = p_part.add_run(part_i_txt)
            r_part.bold = True
            r_part.font.size = Pt(10.5)
            r_part.font.color.rgb = RGBColor(23, 37, 84)
            last_section_title = None
        elif has_mixed_parts and not preserve_order and is_written and not printed_part_ii:
            printed_part_ii = True
            if separate_sheets and printed_part_i:
                p_sep_end = doc.add_paragraph()
                p_sep_end.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_sep_end.paragraph_format.space_before = Pt(10)
                p_sep_end.paragraph_format.space_after = Pt(2)
                r_sep_end = p_sep_end.add_run(
                    "— END OF PART I (OBJECTIVE MULTIPLE CHOICE SHEET) —"
                    if is_en
                    else "— HẾT PHẦN I (THÍ SINH NỘP LẠI TỜ ĐỀ & PHIẾU TRẮC NGHIỆM KHI HẾT GIỜ PHẦN I) —"
                )
                r_sep_end.bold = True
                r_sep_end.font.size = Pt(9.5)
                r_sep_end.font.color.rgb = RGBColor(71, 85, 105)
                doc.add_page_break()
                cls._add_exam_header_table(
                    doc, university=university, faculty=faculty, exam_title=exam_title,
                    subject=subject, exam_code=exam_code, duration_minutes=duration_minutes,
                    has_mixed_parts=has_mixed_parts, is_en=is_en, custom_stu_name=custom_stu_name,
                    custom_stu_id=custom_stu_id, custom_code_lbl=custom_code_lbl,
                )
            doc.add_paragraph().paragraph_format.space_after = Pt(4)
            b_tbl = doc.add_table(rows=1, cols=1)
            b_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            b_tbl.autofit = False
            b_cell = b_tbl.rows[0].cells[0]
            b_cell.width = Inches(7.0)
            cls._set_cell_background(b_cell, "FFFBEB")
            cls._set_table_outer_box(b_tbl, border_hex="92400E", sz="10")
            cls._set_cell_margins(b_cell, top=80, bottom=80, left=140, right=140)
            p_part = b_cell.paragraphs[0]
            p_part.paragraph_format.space_before, p_part.paragraph_format.space_after = Pt(0), Pt(0)
            part_ii_txt = custom_p2 or ("PART II: WRITTEN & CONSTRUCTED RESPONSE" if is_en else "PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY")
            r_part = p_part.add_run(part_ii_txt)
            r_part.bold = True
            r_part.font.size = Pt(10.5)
            r_part.font.color.rgb = RGBColor(69, 26, 3)
            last_section_title = None

        raw_sec_title = resolve_section_title(q)
        sec_title = normalize_section_header(raw_sec_title, has_mixed_parts, exam_lang)
        if sec_title and sec_title != last_section_title:
            last_section_title = sec_title
            p_sec = doc.add_paragraph()
            p_sec.paragraph_format.space_before = Pt(10)
            p_sec.paragraph_format.space_after = Pt(4)
            p_sec.paragraph_format.keep_with_next = True
            cls._set_paragraph_bottom_border(p_sec, hex_color="1E293B", sz="10")
            r_sec = p_sec.add_run(sec_title.upper())
            r_sec.bold = True
            r_sec.font.size = Pt(11)

        # 1. Hỗ trợ câu hỏi chùm (Reading Passage / Cloze / Case Study) kể cả ảnh bài đọc
        passage_data = q.get("passageData") or q.get("passage_data")
        if passage_data:
            p_id = (
                passage_data.get("passageId")
                or passage_data.get("id")
                or passage_data.get("title")
                or str(passage_data.get("content") or "")[:80]
                or passage_data.get("imageUrl")
                or passage_data.get("image_url")
            )
            if p_id and p_id != last_passage_id:
                last_passage_id = p_id
                pas_tbl = doc.add_table(rows=1, cols=1)
                pas_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                pas_tbl.autofit = False
                pas_cell = pas_tbl.rows[0].cells[0]
                pas_cell.width = Inches(7.0)
                cls._set_cell_background(pas_cell, "FAF5FF")
                cls._set_table_outer_box(pas_tbl, border_hex="D8B4FE", sz="8")
                cls._set_cell_margins(pas_cell, top=90, bottom=90, left=130, right=130)

                p_pas_h = pas_cell.paragraphs[0]
                p_pas_h.paragraph_format.space_before = Pt(0)
                p_pas_h.paragraph_format.space_after = Pt(3)
                pas_title_txt = passage_data.get("title") or (
                    "Shared Reading Passage / Context" if is_en else "Bài đọc / Tình huống dùng chung"
                )
                add_formatted_math_runs(
                    p_pas_h,
                    pas_title_txt,
                    bold=True,
                    font_size_pt=10,
                    color_rgb=RGBColor(88, 28, 135),
                )

                p_pas_body = pas_cell.add_paragraph()
                p_pas_body.paragraph_format.space_before = Pt(0)
                p_pas_body.paragraph_format.space_after = Pt(2)
                add_formatted_math_runs(p_pas_body, str(passage_data.get("content", "")), font_size_pt=10)

                p_img_ref = passage_data.get("imageUrl") or passage_data.get("image_url")
                if p_img_ref:
                    p_img_res = cls._resolve_image_stream(p_img_ref)
                    if p_img_res:
                        p_stream, pow_px, poh_px = p_img_res
                        p_w = min(5.4, 5.4)
                        p_h = p_w * (poh_px / max(pow_px, 1.0))
                        if p_h > 2.8:
                            p_h = 2.8
                            p_w = p_h / max(poh_px / max(pow_px, 1.0), 0.1)
                        p_pas_img = pas_cell.add_paragraph()
                        p_pas_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        p_pas_img.add_run().add_picture(p_stream, width=Inches(p_w), height=Inches(p_h))

        p_q = doc.add_paragraph()
        p_q.paragraph_format.space_before = Pt(8)
        p_q.paragraph_format.space_after = Pt(3)
        p_q.paragraph_format.keep_with_next = True

        r_num = p_q.add_run(f"Question {display_num}: " if is_en else f"Câu {display_num}: ")
        r_num.bold = True
        r_num.font.size = Pt(10.5)
        q_pts = q.get("points")
        pts_num = 0.0
        if show_points and q_pts is not None:
            try:
                pts_num = float(str(q_pts).replace(",", ".").strip() or 0)
            except (ValueError, TypeError):
                pts_num = 0.0
        if pts_num > 0:
            pts_val = f"{pts_num:g}"
            r_pts = p_q.add_run(f"({pts_val} {'pts' if is_en else 'điểm'}) ")
            r_pts.bold = True
            r_pts.font.size = Pt(9.5)
            r_pts.font.color.rgb = RGBColor(15, 118, 110)
        raw_q_text = q.get("question") or q.get("question_text") or ""
        add_formatted_math_runs(p_q, str(raw_q_text), font_size_pt=10.5)

        # Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi
        cls._insert_question_diagram(doc, q)

        # 2. Xử lý đồng bộ theo (QuestionType × AnswerMode)
        statements = q.get("statements") or []
        options = q.get("options", [])

        if q_type == "TRUE_FALSE_GROUP" or (statements and q_type != "MULTIPLE_RESPONSE"):
            for stmt in statements:
                p_stmt = doc.add_paragraph()
                p_stmt.paragraph_format.left_indent = Inches(0.25)
                p_stmt.paragraph_format.space_after = Pt(2)
                s_label = stmt.get("label", "")
                s_raw = str(stmt.get("text", ""))
                if q_mode == "WRITTEN":
                    r_sl = p_stmt.add_run(f"{s_label}) ")
                    r_sl.bold = True
                    add_formatted_math_runs(p_stmt, s_raw, font_size_pt=10)
                    p_stmt.add_run("     [  ] True   [  ] False" if is_en else "     [  ] Đúng   [  ] Sai")
                else:
                    r_sl = p_stmt.add_run(f"{s_label}) [ {'T / F' if is_en else 'Đ / S'} ]  ")
                    r_sl.bold = True
                    add_formatted_math_runs(p_stmt, s_raw, font_size_pt=10)
        elif q_type == "MULTIPLE_RESPONSE" and statements and not options:
            for stmt in statements:
                p_stmt = doc.add_paragraph()
                p_stmt.paragraph_format.left_indent = Inches(0.25)
                p_stmt.paragraph_format.space_after = Pt(2)
                r_sl = p_stmt.add_run(f"[  ] {stmt.get('label', '')}) ")
                r_sl.bold = True
                add_formatted_math_runs(p_stmt, str(stmt.get("text", "")), font_size_pt=10)
        if q_type == "MATCHING":
            left_lines, right_lines, _ = extract_matching_display(q)
            m_table = doc.add_table(rows=max(len(left_lines), len(right_lines), 1) + 1, cols=3)
            m_table.alignment = WD_TABLE_ALIGNMENT.CENTER
            m_table.autofit = False
            col_widths = [Inches(2.7), Inches(0.85), Inches(2.7)]
            m_table.rows[0].cells[0].paragraphs[0].add_run("COLUMN A" if is_en else "CỘT A").bold = True
            m_table.rows[0].cells[1].text = ""
            m_table.rows[0].cells[2].paragraphs[0].add_run("COLUMN B" if is_en else "CỘT B").bold = True
            for r_i in range(max(len(left_lines), len(right_lines))):
                row_c = m_table.rows[r_i + 1].cells
                if r_i < len(left_lines):
                    add_formatted_math_runs(row_c[0].paragraphs[0], str(left_lines[r_i]), font_size_pt=9.5)
                if r_i < len(right_lines):
                    add_formatted_math_runs(row_c[2].paragraphs[0], str(right_lines[r_i]), font_size_pt=9.5)
            for row in m_table.rows:
                for c_i, w_in in enumerate(col_widths):
                    row.cells[c_i].width = w_in
            if q_mode == "WRITTEN" and left_lines:
                p_m_ans = doc.add_paragraph()
                p_m_ans.paragraph_format.left_indent = Inches(0.25)
                m_prefix = "Pairs: " if is_en else "Ghi cặp ghép: "
                p_m_ans.add_run(m_prefix + "  ;  ".join([f"{m_i + 1} - ____" for m_i in range(len(left_lines))]))

        if (q_type in ("SHORT_ANSWER", "GROUP_PASSAGE")) and q_mode != "MCQ_OMR":
            if q_mode == "OMR_2025":
                p_sa = doc.add_paragraph()
                p_sa.paragraph_format.left_indent = Inches(0.25)
                p_sa.paragraph_format.space_after = Pt(4)
                p_sa.add_run(
                    "Numeric answer (max 4 chars): [___][___][___][___]"
                    if is_en
                    else "Điền kết quả số (tối đa 4 ký tự): [___][___][___][___]"
                )
            else:
                eff_q = q if (q.get("answerLines") is not None or q.get("answer_lines") is not None) else {**q, "answerLines": 1}
                line_cnt, spacing_mode, width_pct = resolve_essay_line_config(eff_q)
                lbl = "Answer:" if is_en else "Đáp án / Trả lời:"
                # Khổ A4 rộng 8.27 in, lề trái/phải 0.6 in -> vùng in 7.07 in; trừ thụt lề 0.25 in còn 6.82 in
                tab_pos_in = 0.25 + 6.82 * (width_pct / 100.0)
                if line_cnt == 0:
                    p_sa_zero = doc.add_paragraph()
                    p_sa_zero.paragraph_format.left_indent = Inches(0.25)
                    p_sa_zero.paragraph_format.space_after = Pt(4)
                    p_sa_zero.add_run(lbl).italic = True
                elif line_cnt == 1:
                    p_sa = doc.add_paragraph()
                    p_sa.paragraph_format.left_indent = Inches(0.25)
                    p_sa.paragraph_format.space_after = Pt(4)
                    if WD_TAB_ALIGNMENT is not None and WD_TAB_LEADER is not None:
                        p_sa.paragraph_format.tab_stops.add_tab_stop(
                            Inches(max(2.2, tab_pos_in)),
                            WD_TAB_ALIGNMENT.RIGHT,
                            WD_TAB_LEADER.LINES,
                        )
                        p_sa.add_run(f"{lbl} ________\t")
                    else:
                        under_len = max(14, int(52 * (width_pct / 100.0)))
                        p_sa.add_run(f"{lbl} {'_' * under_len}")
                else:
                    p_sa_lbl = doc.add_paragraph()
                    p_sa_lbl.paragraph_format.left_indent = Inches(0.25)
                    p_sa_lbl.paragraph_format.space_after = Pt(1)
                    p_sa_lbl.add_run(lbl).italic = True
                    _append_dotted_lines(doc, line_cnt, spacing_mode, width_pct, WD_TAB_ALIGNMENT, WD_TAB_LEADER)
        elif q_type == "MULTIPLE_RESPONSE" and q_mode == "WRITTEN" and options:
            for opt in options:
                p_opt = doc.add_paragraph()
                p_opt.paragraph_format.left_indent = Inches(0.25)
                p_opt.paragraph_format.space_after = Pt(2)
                r_lbl = p_opt.add_run(f"[  ] {opt.get('label', '')}. ")
                r_lbl.bold = True
                r_lbl.font.size = Pt(10)
                opt_raw = format_tf_option_text_for_lang(str(opt.get("text") or ""), exam_lang)
                add_formatted_math_runs(p_opt, opt_raw, font_size_pt=10)
        elif q_type == "ESSAY" or (q_type == "MULTIPLE_RESPONSE" and q_mode == "WRITTEN" and not statements):
            line_cnt, spacing_mode, width_pct = resolve_essay_line_config(q)
            _append_dotted_lines(doc, line_cnt, spacing_mode, width_pct, WD_TAB_ALIGNMENT, WD_TAB_LEADER)
        elif q_mode == "MCQ_OMR" and options:
            if should_use_two_col_options(options):
                num_rows = (len(options) + 1) // 2
                opt_tbl = doc.add_table(rows=num_rows, cols=2)
                opt_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                opt_tbl.autofit = False
                cls._clear_table_borders(opt_tbl)
                for o_idx, opt in enumerate(options):
                    r_idx = o_idx // 2
                    c_idx = o_idx % 2
                    cell = opt_tbl.rows[r_idx].cells[c_idx]
                    cell.width = Inches(3.45)
                    cls._set_cell_margins(cell, top=25, bottom=25, left=140 if c_idx == 0 else 80, right=60)
                    p_o = cell.paragraphs[0]
                    p_o.paragraph_format.space_before = Pt(0)
                    p_o.paragraph_format.space_after = Pt(1)
                    r_lbl = p_o.add_run(f"{opt.get('label', '')}. ")
                    r_lbl.bold = True
                    r_lbl.font.size = Pt(10)
                    opt_raw = format_tf_option_text_for_lang(str(opt.get("text") or ""), exam_lang)
                    add_formatted_math_runs(p_o, opt_raw, font_size_pt=10)
            else:
                for opt in options:
                    p_opt = doc.add_paragraph()
                    p_opt.paragraph_format.left_indent = Inches(0.25)
                    p_opt.paragraph_format.space_after = Pt(2)
                    r_lbl = p_opt.add_run(f"{opt.get('label', '')}. ")
                    r_lbl.bold = True
                    r_lbl.font.size = Pt(10)
                    opt_raw = format_tf_option_text_for_lang(str(opt.get("text") or ""), exam_lang)
                    add_formatted_math_runs(p_opt, opt_raw, font_size_pt=10)

        correct_label, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)

        answer_keys.append({
            "idx": display_num,
            "part_prefix": ("P2-" if is_en else "TL-") if (has_mixed_parts and is_written and part_numbering_mode == "restart") else "",
            "label": correct_label, "explanation": full_exp,
        })

    p_end = doc.add_paragraph()
    p_end.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_end.paragraph_format.space_before = Pt(10)
    r_end = p_end.add_run(custom_footer or ("— END OF EXAM (No reference materials permitted) —" if is_en else "— HẾT (Sinh viên không được sử dụng tài liệu) —"))
    r_end.bold, r_end.font.size, r_end.font.color.rgb = True, Pt(9.5), RGBColor(100, 116, 139)
    return answer_keys
