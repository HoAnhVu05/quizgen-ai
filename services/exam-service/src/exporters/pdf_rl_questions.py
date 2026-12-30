# -*- coding: utf-8 -*-
"""ReportLab question flowable builder for exam PDFs."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape as _rl_xml_escape

from .blueprint_helpers import (
    clean_latex_to_text,
    compute_section_aware_numbers,
    extract_matching_display,
    format_tf_option_text_for_lang,
    get_part_aware_question_number,
    get_question_type,
    normalize_section_header,
    partition_exam_questions,
    repair_latex_control_chars,
    resolve_answer_key_and_explanation,
    resolve_answer_mode,
    resolve_essay_line_config,
    resolve_image_layout,
    resolve_image_offset,
    resolve_section_title,
)
from .pdf_rl_common import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    ParagraphStyle,
    RLImage,
    RL_MM,
    Spacer,
    Table,
    TableStyle,
    _resolve_image_stream,
    rl_colors,
)


def append_reportlab_questions(
    story: list,
    questions: List[Dict[str, Any]],
    *,
    exam_standard: Optional[str],
    exam_lang: str,
    is_en: bool,
    part_numbering_mode: str,
    separate_sheets: bool,
    style_exam_title: Any,
    style_q: Any,
    style_opt: Any,
    style_caption: Any,
    style_passage_box: Any,
    style_section_left: Any,
    _append_rl_header_block: Any,
    PageBreakCls: Any,
) -> Tuple[list, list]:
    """Build question flowables and return (ordered_qs, answer_keys)."""
    PageBreak = PageBreakCls
    # 3. Phân tách Phần I (OMR) và Phần II (Tự luận/Giấy) & danh sách câu hỏi
    omr_qs, written_qs, ordered_qs, has_mixed_parts, has_omr_2025 = partition_exam_questions(questions, exam_standard)
    omr_count = len(omr_qs)

    answer_keys = []
    MAX_IMG_W_PT = 380.0  # ~134 mm, chuẩn lề A4
    MAX_IMG_H_PT = 200.0  # ~70 mm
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
            story.append(Spacer(1, 2 * RL_MM))
            part_label = (
                f"PART I: OBJECTIVE MULTIPLE CHOICE ({'2025 STANDARD' if has_omr_2025 else 'OMR A–B–C–D'})"
                if is_en
                else f"PHẦN I: TRẮC NGHIỆM KHÁCH QUAN ({'CHUẨN BỘ GD&amp;ĐT 2025' if has_omr_2025 else 'TÔ PHIẾU OMR A–B–C–D'})"
            )
            story.append(Paragraph(f"<b>{part_label}</b>", style_exam_title))
            story.append(HRFlowable(width="100%", thickness=1.2, color=rl_colors.HexColor("#1e3a8a"), spaceBefore=1, spaceAfter=2 * RL_MM))
            last_section_title = None
        elif has_mixed_parts and is_written and not printed_part_ii:
            printed_part_ii = True
            if separate_sheets and printed_part_i:
                story.append(Spacer(1, 3 * RL_MM))
                story.append(Paragraph(
                    "<i>— END OF PART I —</i>" if is_en else "<i>— HẾT PHẦN I (THÍ SINH NỘP LẠI TỜ TRẮC NGHIỆM) —</i>",
                    style_caption,
                ))
                story.append(PageBreak())
                _append_rl_header_block()
            story.append(Spacer(1, 4 * RL_MM))
            part_ii_lbl = "PART II: WRITTEN &amp; CONSTRUCTED RESPONSE" if is_en else "PHẦN II: TỰ LUẬN &amp; LÀM BÀI TRỰC TIẾP TRÊN GIẤY"
            story.append(Paragraph(f"<b>{part_ii_lbl}</b>", style_exam_title))
            story.append(HRFlowable(width="100%", thickness=1.2, color=rl_colors.HexColor("#92400e"), spaceBefore=1, spaceAfter=2 * RL_MM))
            last_section_title = None

        raw_sec_title = resolve_section_title(q)
        sec_title = normalize_section_header(raw_sec_title, has_mixed_parts, exam_lang)
        if sec_title and sec_title != last_section_title:
            last_section_title = sec_title
            story.append(Spacer(1, 3 * RL_MM))
            story.append(Paragraph(f"<b>{_rl_xml_escape(clean_latex_to_text(sec_title.upper()))}</b>", style_section_left))
            story.append(HRFlowable(width="100%", thickness=0.8, color=rl_colors.HexColor("#1e293b"), spaceBefore=1, spaceAfter=2 * RL_MM))

        # Khối bài đọc dùng chung cho câu hỏi chùm (Reading Comprehension / Cloze / Case Study)
        passage_data = q.get("passageData") or q.get("passage_data")
        if passage_data:
            p_id = passage_data.get("passageId") or passage_data.get("id") or passage_data.get("title") or str(passage_data.get("content") or "")[:80]
            if p_id != last_passage_id:
                last_passage_id = p_id
                pas_def = "SHARED PASSAGE / CONTEXT" if is_en else "BÀI ĐỌC / TÌNH HUỐNG DÙNG CHUNG"
                p_title = _rl_xml_escape(clean_latex_to_text(passage_data.get("title", pas_def)))
                p_content = _rl_xml_escape(clean_latex_to_text(passage_data.get("content", ""))).replace("\n", "<br/>")
                box_rows = [[
                    Paragraph(f"<b>{pas_def}: {p_title}</b><br/><br/>{p_content}", style_passage_box)
                ]]
                p_img_ref = passage_data.get("imageUrl") or passage_data.get("image_url")
                if p_img_ref:
                    p_res = _resolve_image_stream(p_img_ref)
                    if p_res:
                        p_stream, p_ow, p_oh = p_res
                        pw = min(380.0, float(p_ow or 300))
                        ph = pw * (p_oh / max(p_ow, 1.0))
                        if ph > 180.0:
                            ph = 180.0
                            pw = ph / max(p_oh / max(p_ow, 1.0), 0.1)
                        try:
                            p_rl_img = RLImage(p_stream, width=pw, height=ph)
                            p_rl_img.hAlign = "CENTER"
                            box_rows.append([p_rl_img])
                        except Exception:
                            pass
                box_table = Table(box_rows, colWidths=[493])
                box_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), rl_colors.HexColor("#faf5ff")),
                    ('BOX', (0, 0), (-1, -1), 0.8, rl_colors.HexColor("#d8b4fe")),
                    ('LEFTPADDING', (0, 0), (-1, -1), 10),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 10),
                    ('TOPPADDING', (0, 0), (-1, -1), 8),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ]))
                story.append(Spacer(1, 3 * RL_MM))
                story.append(box_table)
                story.append(Spacer(1, 2 * RL_MM))

        q_flowables = []
        raw_q_text = q.get("question") or q.get("question_text") or ""
        q_text = _rl_xml_escape(clean_latex_to_text(raw_q_text)).replace("\n", "<br/>")
        q_prefix = f"Question {display_num}:" if is_en else f"Câu {display_num}:"
        q_flowables.append(Paragraph(f"<b>{q_prefix}</b> {q_text}", style_q))

        # Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi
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
                target_w = 480.0 * (width_pct / 100.0)
                max_h = 260.0 if width_pct >= 80 else MAX_IMG_H_PT
                aspect = orig_h / max(orig_w, 1.0)
                calc_w = target_w
                calc_h = calc_w * aspect
                if calc_h > max_h:
                    calc_h = max_h
                    calc_w = calc_h / aspect

                try:
                    rl_img = RLImage(stream, width=calc_w, height=calc_h)
                    left_pad = max(0.0, (480.0 - calc_w) * (offset_pct / 100.0))
                    q_flowables.append(Spacer(1, 2 * RL_MM))
                    if left_pad > 2.0:
                        pad_tbl = Table([["", rl_img]], colWidths=[left_pad, calc_w], hAlign="LEFT")
                        pad_tbl.setStyle(TableStyle([
                            ("LEFTPADDING", (0, 0), (-1, -1), 0),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                            ("TOPPADDING", (0, 0), (-1, -1), 0),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                        ]))
                        q_flowables.append(pad_tbl)
                    else:
                        rl_img.hAlign = "LEFT"
                        q_flowables.append(rl_img)

                    caption = (
                        q.get("imageCaption") or
                        q.get("image_caption") or
                        q.get("caption") or
                        q.get("diagramCaption") or
                        q.get("diagram_caption") or
                        ""
                    )
                    if caption:
                        cap_align_num = 0 if align_str == "left" else (2 if align_str == "right" else 1)
                        cap_style = ParagraphStyle(
                            f"Cap_{idx}",
                            parent=style_caption,
                            alignment=cap_align_num,
                        )
                        q_flowables.append(Paragraph(f"({_rl_xml_escape(clean_latex_to_text(str(caption)))})", cap_style))
                    else:
                        q_flowables.append(Spacer(1, 2 * RL_MM))
                except Exception:
                    pass

        # Xử lý đồng bộ theo (QuestionType × AnswerMode)
        statements = q.get("statements") or []
        options = q.get("options", [])

        if q_type == "TRUE_FALSE_GROUP" and statements:
            for stmt in statements:
                s_label = _rl_xml_escape(str(stmt.get("label", "")))
                s_text = _rl_xml_escape(clean_latex_to_text(str(stmt.get("text", ""))))
                if q_mode == "WRITTEN":
                    tf_line = (
                        f"<b>{s_label})</b> {s_text} &nbsp;&nbsp;&nbsp; [ &nbsp; ] True &nbsp;&nbsp; [ &nbsp; ] False"
                        if is_en
                        else f"<b>{s_label})</b> {s_text} &nbsp;&nbsp;&nbsp; [ &nbsp; ] Đúng &nbsp;&nbsp; [ &nbsp; ] Sai"
                    )
                    q_flowables.append(Paragraph(tf_line, style_opt))
                else:
                    q_flowables.append(Paragraph(f"<b>{s_label})</b> [ {'T / F' if is_en else 'Đ / S'} ] &nbsp;&nbsp; {s_text}", style_opt))
        if q_type == "MATCHING":
            left_lines, right_lines, _ = extract_matching_display(q)
            col_a_lbl = "<b>COLUMN A</b>" if is_en else "<b>CỘT A</b>"
            col_b_lbl = "<b>COLUMN B</b>" if is_en else "<b>CỘT B</b>"
            m_rows = [[Paragraph(col_a_lbl, style_opt), Paragraph("", style_opt), Paragraph(col_b_lbl, style_opt)]]
            for r_i in range(max(len(left_lines), len(right_lines))):
                l_txt = _rl_xml_escape(clean_latex_to_text(left_lines[r_i])) if r_i < len(left_lines) else ""
                r_txt = _rl_xml_escape(clean_latex_to_text(right_lines[r_i])) if r_i < len(right_lines) else ""
                m_rows.append([Paragraph(l_txt, style_opt), Paragraph("", style_opt), Paragraph(r_txt, style_opt)])
            m_table = Table(m_rows, colWidths=[205, 70, 205])
            m_table.setStyle(TableStyle([
                ('BOX', (0, 0), (0, -1), 0.5, rl_colors.HexColor("#cbd5e1")),
                ('INNERGRID', (0, 0), (0, -1), 0.4, rl_colors.HexColor("#e2e8f0")),
                ('BOX', (2, 0), (2, -1), 0.5, rl_colors.HexColor("#cbd5e1")),
                ('INNERGRID', (2, 0), (2, -1), 0.4, rl_colors.HexColor("#e2e8f0")),
                ('BACKGROUND', (0, 0), (0, 0), rl_colors.HexColor("#f1f5f9")),
                ('BACKGROUND', (2, 0), (2, 0), rl_colors.HexColor("#f1f5f9")),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ]))
            q_flowables.append(Spacer(1, 2 * RL_MM))
            q_flowables.append(m_table)
            if q_mode == "WRITTEN" and left_lines:
                q_flowables.append(Spacer(1, 1.5 * RL_MM))
                fill_str = " &nbsp;;&nbsp; ".join([f"{m_i + 1} - ____" for m_i in range(len(left_lines))])
                q_flowables.append(Paragraph(f"<i>{'Pairs:' if is_en else 'Ghi cặp ghép:'}</i> {fill_str}", style_opt))

        if (q_type in ("SHORT_ANSWER", "GROUP_PASSAGE")) and q_mode != "MCQ_OMR":
            if q_mode == "OMR_2025":
                sa_prompt = (
                    "<i>Numeric answer (max 4 chars):</i> [___][___][___][___]"
                    if is_en
                    else "<i>Điền kết quả số (tối đa 4 ký tự):</i> [___][___][___][___]"
                )
                q_flowables.append(Paragraph(sa_prompt, style_opt))
            else:
                line_cnt, spacing_mode, width_pct = resolve_essay_line_config(q)
                if line_cnt <= 1:
                    dot_count = max(14, int(46 * (width_pct / 100.0)))
                    q_flowables.append(Paragraph(f"<i>{'Answer:' if is_en else 'Đáp án / Trả lời:'}</i> {'_' * dot_count}", style_opt))
                else:
                    dot_count = max(25, int(115 * (width_pct / 100.0)))
                    gap_mm = 1.0 if spacing_mode == "compact" else (3.5 if spacing_mode == "wide" else 1.8)
                    q_flowables.append(Paragraph(f"<i>{'Answer:' if is_en else 'Đáp án / Trả lời:'}</i>", style_opt))
                    for _ in range(line_cnt):
                        q_flowables.append(Paragraph("." * dot_count, style_opt))
                        if gap_mm > 1.2:
                            q_flowables.append(Spacer(1, gap_mm * RL_MM))
        elif q_type == "ESSAY" or (q_type == "MULTIPLE_RESPONSE" and q_mode == "WRITTEN"):
            line_cnt, spacing_mode, width_pct = resolve_essay_line_config(q)
            dot_count = max(25, int(115 * (width_pct / 100.0)))
            gap_mm = 0.5 if spacing_mode == "compact" else (3.5 if spacing_mode == "wide" else 1.5)
            for _ in range(line_cnt):
                q_flowables.append(Paragraph("." * dot_count, style_opt))
                if gap_mm > 0.8:
                    q_flowables.append(Spacer(1, gap_mm * RL_MM))
        elif q_mode == "MCQ_OMR":
            for opt in options:
                opt_label = _rl_xml_escape(str(opt.get("label", "A")))
                raw_opt_text = opt.get("text", "")
                opt_text = _rl_xml_escape(format_tf_option_text_for_lang(clean_latex_to_text(str(raw_opt_text)), exam_lang))
                q_flowables.append(Paragraph(f"<b>{opt_label}.</b> {opt_text}", style_opt))

        correct_label, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)

        q_flowables.append(Spacer(1, 2 * RL_MM))
        if len(q_flowables) <= 8:
            story.append(KeepTogether(q_flowables))
        else:
            story.extend(q_flowables)

        answer_keys.append({
            "idx": display_num,
            "part_prefix": ("P2-" if is_en else "TL-") if (has_mixed_parts and is_written and part_numbering_mode == "restart") else "",
            "label": correct_label,
            "explanation": full_exp
        })

    return ordered_qs, answer_keys
