# -*- coding: utf-8 -*-
"""ReportLab A4 exam PDF document builder."""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape as _rl_xml_escape

from .blueprint_helpers import clean_latex_to_text, detect_exam_language, has_machine_scorable_omr
from .pdf_rl_common import (
    HRFlowable,
    PYPDF_AVAILABLE,
    PageBreak,
    Paragraph,
    ParagraphStyle,
    REPORTLAB_AVAILABLE,
    RL_A4,
    RL_MM,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
    getSampleStyleSheet,
    pypdf,
    rl_colors,
)
from .pdf_rl_questions import append_reportlab_questions


class _ReportLabDocMixin:
    @classmethod
    def generate_pdf(
        cls,
        exam_title: str,
        subject: str,
        exam_code: str,
        questions: List[Dict[str, Any]],
        university: str = "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM",
        faculty: str = "Khoa Công nghệ Thông tin",
        duration_minutes: int = 60,
        include_answer_key: bool = True,
        include_explanation: bool = False,
        include_omr_sheet: bool = False,
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        exam_language: Optional[str] = None,
        paper_meta: Optional[Dict[str, Any]] = None,
    ) -> bytes:
        """
        Sinh tài liệu đề thi PDF hoàn chỉnh bằng ReportLab Platypus:
        - Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi
        - Căn chỉnh kích thước chuẩn lề in A4, giữ nguyên tỷ lệ khung hình
        - Bảng ma trận đáp án 5 cột
        - Ghép Phiếu trả lời trắc nghiệm OMR 50 câu chuẩn thi đại học
        """
        exam_lang = detect_exam_language(questions, subject, exam_title, explicit_lang=exam_language)
        is_en = exam_lang == "en"
        font_name = cls.setup_fonts()
        bold_font = f"{font_name}-Bold" if font_name != "Helvetica" else "Helvetica-Bold"
        italic_font = f"{font_name}-Italic" if font_name != "Helvetica" else "Helvetica-Oblique"

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=RL_A4,
            leftMargin=18 * RL_MM,
            rightMargin=18 * RL_MM,
            topMargin=15 * RL_MM,
            bottomMargin=15 * RL_MM
        )

        styles = getSampleStyleSheet()

        # Styles tùy biến
        style_u_left = ParagraphStyle(
            "ULeft",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=10,
            leading=13,
            alignment=0,
            textColor=rl_colors.HexColor("#0f172a")
        )
        style_f_left = ParagraphStyle(
            "FLeft",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=9,
            leading=12,
            alignment=0,
            textColor=rl_colors.HexColor("#334155")
        )
        style_right_title = ParagraphStyle(
            "RTitle",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=10,
            leading=13,
            alignment=2,
            textColor=rl_colors.HexColor("#0f172a")
        )
        style_right_sub = ParagraphStyle(
            "RSub",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=9,
            leading=12,
            alignment=2,
            textColor=rl_colors.HexColor("#334155")
        )
        style_right_note = ParagraphStyle(
            "RNote",
            parent=styles["Normal"],
            fontName=italic_font,
            fontSize=8,
            leading=11,
            alignment=2,
            textColor=rl_colors.HexColor("#64748b")
        )
        style_exam_title = ParagraphStyle(
            "ExamTitle",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=13,
            leading=16,
            alignment=1,
            textColor=rl_colors.HexColor("#0f172a")
        )
        style_q = ParagraphStyle(
            "QuestionText",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=9.5,
            leading=13.5,
            spaceBefore=6,
            spaceAfter=3,
            textColor=rl_colors.HexColor("#0f172a")
        )
        style_caption = ParagraphStyle(
            "ImageCaption",
            parent=styles["Normal"],
            fontName=italic_font,
            fontSize=8.5,
            leading=11.5,
            alignment=1,
            textColor=rl_colors.HexColor("#64748b"),
            spaceBefore=2,
            spaceAfter=4
        )
        style_opt = ParagraphStyle(
            "OptionText",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=9,
            leading=12.5,
            leftIndent=15,
            spaceBefore=1,
            spaceAfter=1.5,
            textColor=rl_colors.HexColor("#1e293b")
        )
        style_passage_box = ParagraphStyle(
            "PassageBox",
            parent=styles["Normal"],
            fontName=italic_font,
            fontSize=9,
            leading=13,
            textColor=rl_colors.HexColor("#1e293b"),
            spaceBefore=4,
            spaceAfter=4
        )
        style_section_left = ParagraphStyle(
            "SectionLeft",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=10.5,
            leading=14,
            alignment=0,
            textColor=rl_colors.HexColor("#0f172a"),
            spaceBefore=6,
            spaceAfter=3
        )

        story = []
        meta = paper_meta if isinstance(paper_meta, dict) else {}
        separate_sheets = bool(meta.get("separatePartSheets") or meta.get("separate_part_sheets"))

        def _append_rl_header_block() -> None:
            e_subj = _rl_xml_escape(str(subject or ""))
            e_code = _rl_xml_escape(str(exam_code or ""))
            e_univ = _rl_xml_escape(str(university or "").upper())
            e_fac = _rl_xml_escape(str(faculty or "").upper())
            e_title = _rl_xml_escape(str(exam_title or "").upper())
            right_hdr_html = (
                f"EXAMINATION PAPER<br/>Subject: {e_subj}<br/>Test Code: <b>{e_code}</b> | Time: {duration_minutes} mins<br/><i>(No reference materials permitted)</i>"
                if is_en
                else f"ĐỀ THI KẾT THÚC HỌC PHẦN<br/>Môn thi: {e_subj}<br/>Mã đề: <b>{e_code}</b> | Thời gian: {duration_minutes} phút<br/><i>(Thí sinh không được sử dụng tài liệu)</i>"
            )
            header_data = [
                [
                    Paragraph(f"{e_univ}<br/>{e_fac}<br/>------------------------", style_u_left),
                    Paragraph(right_hdr_html, style_right_title)
                ]
            ]
            # Khổ A4 rộng 595.28 pt, lề 36mm = 102pt -> chiều rộng bảng: 493 pt
            header_table = Table(header_data, colWidths=[250, 243])
            header_table.setStyle(TableStyle([
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('LEFTPADDING', (0, 0), (-1, -1), 0),
                ('RIGHTPADDING', (0, 0), (-1, -1), 0),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ]))
            story.append(header_table)
            story.append(Spacer(1, 4 * RL_MM))
            story.append(Paragraph(e_title, style_exam_title))
            story.append(Spacer(1, 2 * RL_MM))
            story.append(HRFlowable(width="100%", thickness=1, color=rl_colors.HexColor("#cbd5e1"), spaceBefore=1, spaceAfter=4 * RL_MM))

        # 1-2. Header + Tiêu đề Đề thi
        _append_rl_header_block()


        ordered_qs, answer_keys = append_reportlab_questions(
            story,
            questions,
            exam_standard=exam_standard,
            exam_lang=exam_lang,
            is_en=is_en,
            part_numbering_mode=part_numbering_mode,
            separate_sheets=separate_sheets,
            style_exam_title=style_exam_title,
            style_q=style_q,
            style_opt=style_opt,
            style_caption=style_caption,
            style_passage_box=style_passage_box,
            style_section_left=style_section_left,
            _append_rl_header_block=_append_rl_header_block,
            PageBreakCls=PageBreak,
        )

        # 4. Phụ lục: Bảng đáp án chuẩn
        if include_answer_key and answer_keys:
            story.append(PageBreak())
            e_key_code = _rl_xml_escape(str(exam_code or ""))
            story.append(Paragraph(
                f"ANSWER KEY - TEST CODE {e_key_code}" if is_en else f"BẢNG ĐÁP ÁN CHUẨN - MÃ ĐỀ {e_key_code}",
                style_exam_title,
            ))
            story.append(Spacer(1, 4 * RL_MM))

            # Bảng ma trận 5 cột
            table_rows = [["Q - Key" if is_en else "Câu - ĐA"] * 5]
            curr_row = []
            for item in answer_keys:
                q_word = "Q" if is_en else "Câu "
                curr_row.append(f"{item.get('part_prefix', '')}{q_word}{item['idx']}: {item['label']}")
                if len(curr_row) == 5:
                    table_rows.append(curr_row)
                    curr_row = []
            if curr_row:
                while len(curr_row) < 5:
                    curr_row.append("")
                table_rows.append(curr_row)

            ans_table = Table(table_rows, colWidths=[98] * 5)
            ans_table.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, -1), font_name),
                ('FONTSIZE', (0, 0), (-1, -1), 8.5),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('BACKGROUND', (0, 0), (-1, 0), rl_colors.HexColor("#e2e8f0")),
                ('TEXTCOLOR', (0, 0), (-1, 0), rl_colors.HexColor("#0f172a")),
                ('FONTNAME', (0, 0), (-1, 0), bold_font),
                ('GRID', (0, 0), (-1, -1), 0.5, rl_colors.HexColor("#cbd5e1")),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [rl_colors.white, rl_colors.HexColor("#f8fafc")]),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ]))
            story.append(ans_table)

            if include_explanation:
                story.append(Spacer(1, 6 * RL_MM))
                story.append(Paragraph(
                    "DETAILED EXPLANATIONS & REFERENCES" if is_en else "HƯỚNG DẪN GIẢI CHI TIẾT & CĂN CỨ HỌC THUẬT",
                    style_right_title,
                ))
                story.append(Spacer(1, 2 * RL_MM))
                for item in answer_keys:
                    if item.get("explanation"):
                        exp_text = _rl_xml_escape(clean_latex_to_text(str(item["explanation"])))
                        exp_hdr = (
                            f"{item.get('part_prefix', '')}Question {item['idx']} (Answer {item['label']}):"
                            if is_en
                            else f"{item.get('part_prefix', '')}Câu {item['idx']} (Đáp án {item['label']}):"
                        )
                        p_exp = Paragraph(f"<b>{_rl_xml_escape(exp_hdr)}</b> {exp_text}", style_q)
                        story.append(p_exp)

        doc.build(story)
        buf.seek(0)
        exam_bytes = buf.getvalue()

        # 5. Nếu có yêu cầu Phiếu OMR và đề có câu hỏi tô máy: ghép phiếu OMR vào cuối PDF bằng pypdf (ẩn với đề 100% Tự luận)
        if include_omr_sheet and PYPDF_AVAILABLE and has_machine_scorable_omr(ordered_qs, exam_standard):
            try:
                omr_bytes = cls.generate_omr_50_pdf(
                    university=university,
                    faculty=faculty,
                    subject=subject,
                    exam_code=exam_code,
                    questions=ordered_qs,
                    exam_standard=exam_standard,
                    part_numbering_mode=part_numbering_mode,
                )
                writer = pypdf.PdfWriter()
                exam_reader = pypdf.PdfReader(io.BytesIO(exam_bytes))
                for page in exam_reader.pages:
                    writer.add_page(page)

                omr_reader = pypdf.PdfReader(io.BytesIO(omr_bytes))
                for page in omr_reader.pages:
                    writer.add_page(page)

                merged_buf = io.BytesIO()
                writer.write(merged_buf)
                merged_buf.seek(0)
                return merged_buf.getvalue()
            except Exception:
                return exam_bytes

        return exam_bytes
