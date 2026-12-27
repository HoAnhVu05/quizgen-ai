# -*- coding: utf-8 -*-
"""QuizGen AI Exam Word (DOCX) Exporter facade (modularized)."""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

try:
    from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
except ImportError:
    WD_TAB_ALIGNMENT = None
    WD_TAB_LEADER = None

from .blueprint_helpers import (
    compute_section_aware_numbers,
    detect_exam_language,
    has_machine_scorable_omr,
    partition_exam_questions,
)
from .omml_helper import add_formatted_math_runs
from .word_media import _WordMediaMixin
from .word_omr_header import _WordOMRHeaderMixin
from .word_questions import append_word_questions


class WordExamExporter(_WordMediaMixin, _WordOMRHeaderMixin):
    """Unified A4 DOCX exporter preserving Pillow PNG fallback and OMML math."""

    @classmethod
    def _append_exam_paper_to_doc(
        cls,
        doc: Document,
        *,
        exam_title: str,
        subject: str,
        exam_code: str,
        questions: List[Dict[str, Any]],
        university: str,
        faculty: str,
        duration_minutes: int,
        include_answer_key: bool,
        include_explanation: bool,
        include_omr_sheet: bool,
        exam_standard: Optional[str],
        part_numbering_mode: str,
        exam_language: Optional[str],
        paper_meta: Optional[Dict[str, Any]] = None,
    ) -> None:
        meta = paper_meta if isinstance(paper_meta, dict) else {}
        preserve_order = bool(meta.get("customSectionOrder") or meta.get("custom_section_order"))
        separate_sheets = bool(meta.get("separatePartSheets") or meta.get("separate_part_sheets"))
        show_points = bool(meta.get("showPoints") or meta.get("show_points"))
        custom_stu_name = str(meta.get("studentNameLabel") or "").strip()
        custom_stu_id = str(meta.get("studentIdLabel") or "").strip()
        custom_code_lbl = str(meta.get("codeLabel") or "").strip()
        custom_footer = str(meta.get("footerNote") or "").strip()
        custom_p1 = str(meta.get("part1Title") or "").strip()
        custom_p2 = str(meta.get("part2Title") or "").strip()

        exam_lang = detect_exam_language(questions, subject, exam_title, explicit_lang=exam_language)
        is_en = exam_lang == "en"

        # Phân tách hoặc giữ nguyên thứ tự Phần tùy biến theo paper_meta
        omr_qs, written_qs, ordered_qs, has_mixed_parts, has_omr_2025 = partition_exam_questions(
            questions, exam_standard, preserve_order=preserve_order
        )
        omr_count = len(omr_qs)

        cls._add_exam_header_table(
            doc,
            university=university,
            faculty=faculty,
            exam_title=exam_title,
            subject=subject,
            exam_code=exam_code,
            duration_minutes=duration_minutes,
            has_mixed_parts=has_mixed_parts,
            is_en=is_en,
            custom_stu_name=custom_stu_name,
            custom_stu_id=custom_stu_id,
            custom_code_lbl=custom_code_lbl,
        )

        # Danh sách câu hỏi
        answer_keys = []
        last_passage_id = None
        last_section_title = None
        printed_part_i = False
        printed_part_ii = False
        section_nums = compute_section_aware_numbers(
            ordered_qs,
            exam_standard=exam_standard,
            has_mixed_parts=has_mixed_parts and not preserve_order,
            exam_lang=exam_lang,
            part_numbering_mode=part_numbering_mode,
        )


        answer_keys = append_word_questions(
            cls,
            doc,
            ordered_qs,
            section_nums=section_nums,
            exam_standard=exam_standard,
            exam_lang=exam_lang,
            is_en=is_en,
            part_numbering_mode=part_numbering_mode,
            preserve_order=preserve_order,
            separate_sheets=separate_sheets,
            show_points=show_points,
            has_mixed_parts=has_mixed_parts,
            has_omr_2025=has_omr_2025,
            omr_count=omr_count,
            university=university,
            faculty=faculty,
            subject=subject,
            exam_title=exam_title,
            exam_code=exam_code,
            duration_minutes=duration_minutes,
            custom_stu_name=custom_stu_name,
            custom_stu_id=custom_stu_id,
            custom_code_lbl=custom_code_lbl,
            custom_footer=custom_footer,
            custom_p1=custom_p1,
            custom_p2=custom_p2,
            WD_TAB_ALIGNMENT=WD_TAB_ALIGNMENT,
            WD_TAB_LEADER=WD_TAB_LEADER,
        )

        # Bảng đáp án chuẩn ở trang cuối
        if include_answer_key and answer_keys:
            doc.add_page_break()
            p_ans_title = doc.add_paragraph()
            p_ans_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_ans = p_ans_title.add_run(
                f"ANSWER KEY - TEST CODE {exam_code}" if is_en else f"BẢNG ĐÁP ÁN CHUẨN - MÃ ĐỀ {exam_code}"
            )
            r_ans.bold = True
            r_ans.font.size = Pt(13)

            ans_table = doc.add_table(rows=1, cols=5)
            ans_table.alignment = WD_TABLE_ALIGNMENT.CENTER
            hdr_cells = ans_table.rows[0].cells
            for i in range(5):
                hdr_cells[i].text = "Q - Key" if is_en else "Câu - ĐA"

            row_cells = None
            for i, item in enumerate(answer_keys):
                col_idx = i % 5
                if col_idx == 0:
                    row_cells = ans_table.add_row().cells
                q_word = "Q" if is_en else "Câu "
                row_cells[col_idx].text = f"{item.get('part_prefix', '')}{q_word}{item['idx']}: {item['label']}"

            if include_explanation:
                doc.add_paragraph()
                p_exp_header = doc.add_paragraph()
                r_exp = p_exp_header.add_run(
                    "DETAILED EXPLANATIONS & REFERENCES" if is_en else "HƯỚNG DẪN GIẢI CHI TIẾT & CĂN CỨ HỌC THUẬT"
                )
                r_exp.bold = True
                r_exp.font.size = Pt(12)

                for item in answer_keys:
                    if item.get("explanation"):
                        p_item_exp = doc.add_paragraph()
                        item_hdr = (
                            f"{item.get('part_prefix', '')}Question {item['idx']} (Answer {item['label']}): "
                            if is_en
                            else f"{item.get('part_prefix', '')}Câu {item['idx']} (Đáp án {item['label']}): "
                        )
                        r_item_title = p_item_exp.add_run(item_hdr)
                        r_item_title.bold = True
                        add_formatted_math_runs(p_item_exp, str(item["explanation"]), font_size_pt=10)

        # Phiếu trả lời OMR đồng bộ 100% với PDF vector (`omr_sheet_builder`, không gõ text thô `[Đ] [S]`)
        if include_omr_sheet and has_machine_scorable_omr(ordered_qs, exam_standard):
            cls._append_unified_omr_sheet(
                doc=doc,
                questions=ordered_qs,
                university=university,
                faculty=faculty,
                subject=subject,
                exam_code=exam_code,
                exam_standard=exam_standard,
                part_numbering_mode=part_numbering_mode,
                shared_blank_code=False,
                is_new_page=True,
            )

    @classmethod
    def _append_unified_omr_sheet(
        cls,
        *,
        doc: Document,
        questions: List[Dict[str, Any]],
        university: str,
        faculty: str,
        subject: str,
        exam_code: str,
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        shared_blank_code: Optional[bool] = None,
        is_new_page: bool = True,
    ) -> None:
        try:
            from .omr_sheet_builder import append_omr_pages_to_docx, build_omr_pdf_bytes
            from .pdf_exporter import ReportLabExamExporter
        except ImportError:
            from exporters.omr_sheet_builder import append_omr_pages_to_docx, build_omr_pdf_bytes
            from exporters.pdf_exporter import ReportLabExamExporter
        try:
            font_name = ReportLabExamExporter.setup_fonts()
            omr_pdf = build_omr_pdf_bytes(
                font_name=font_name,
                university=university,
                faculty=faculty,
                subject=subject,
                exam_code=exam_code,
                questions=questions,
                exam_standard=exam_standard,
                part_numbering_mode=part_numbering_mode,
                shared_blank_code=shared_blank_code,
            )
            append_omr_pages_to_docx(doc, omr_pdf, is_new_page=is_new_page, dpi=250)
        except Exception as err:
            # Fallback bảng chuẩn A–D nếu môi trường thiếu bộ render PNG (không bao giờ gõ text `[Đ] [S]`)
            import logging
            logging.getLogger("quizgen.word_exporter").warning("[OMR] Falling back to table OMR in DOCX: %s", err)
            cls.draw_omr_50_sheet(
                doc=doc,
                university=university,
                faculty=faculty,
                subject=subject,
                exam_code=exam_code or "___",
                is_new_page=is_new_page,
            )

    @classmethod
    def generate_omr_50_docx(
        cls,
        university: str = "ĐẠI HỌC QUỐC GIA",
        faculty: str = "Khoa Công nghệ Thông tin",
        subject: str = "Môn học",
        exam_code: str = "101",
        questions: Optional[List[Dict[str, Any]]] = None,
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        shared_blank_code: Optional[bool] = None,
    ) -> bytes:
        try:
            from .omr_sheet_builder import build_omr_docx_bytes
            from .pdf_exporter import ReportLabExamExporter
            font_name = ReportLabExamExporter.setup_fonts()
            return build_omr_docx_bytes(
                font_name=font_name,
                university=university,
                faculty=faculty,
                subject=subject,
                exam_code=exam_code,
                questions=questions,
                exam_standard=exam_standard,
                part_numbering_mode=part_numbering_mode,
                shared_blank_code=shared_blank_code,
                dpi=250,
            )
        except Exception as err:
            import logging
            logging.getLogger("quizgen.word_exporter").warning("[OMR] Standalone DOCX PNG fallback: %s", err)
            doc = Document()
            cls.draw_omr_50_sheet(doc=doc, university=university, faculty=faculty, subject=subject, exam_code=exam_code or "___", is_new_page=False)
            out = io.BytesIO()
            doc.save(out)
            out.seek(0)
            return out.getvalue()

    @classmethod
    def generate_docx(
        cls,
        exam_title: str,
        subject: str,
        exam_code: str,
        questions: List[Dict[str, Any]],
        university: str = "ĐẠI HỌC QUỐC GIA",
        faculty: str = "Khoa Công nghệ Thông tin",
        duration_minutes: int = 60,
        include_answer_key: bool = True,
        include_explanation: bool = False,
        include_omr_sheet: bool = True,
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        exam_language: Optional[str] = None,
        paper_meta: Optional[Dict[str, Any]] = None,
        omr_mode: str = "single_shared",
    ) -> bytes:
        return cls.generate_multi_docx(
            variants=[{"examCode": exam_code, "questions": questions}],
            exam_title=exam_title,
            subject=subject,
            university=university,
            faculty=faculty,
            duration_minutes=duration_minutes,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
            include_omr_sheet=include_omr_sheet,
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            paper_meta=paper_meta,
            omr_mode=omr_mode,
        )

    @classmethod
    def generate_multi_docx(
        cls,
        variants: List[Dict[str, Any]],
        exam_title: str,
        subject: str,
        university: str = "ĐẠI HỌC QUỐC GIA",
        faculty: str = "Khoa Công nghệ Thông tin",
        duration_minutes: int = 60,
        include_answer_key: bool = True,
        include_explanation: bool = False,
        include_omr_sheet: bool = True,
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        exam_language: Optional[str] = None,
        paper_meta: Optional[Dict[str, Any]] = None,
        omr_mode: str = "single_shared",
    ) -> bytes:
        doc = Document()
        for section in doc.sections:
            section.page_width = Inches(8.27)
            section.page_height = Inches(11.69)
            section.top_margin = Inches(0.6)
            section.bottom_margin = Inches(0.6)
            section.left_margin = Inches(0.6)
            section.right_margin = Inches(0.6)

        valid_variants = [v for v in (variants or []) if v.get("questions")]
        if not valid_variants:
            raise ValueError("Danh sách câu hỏi không được rỗng.")
        eff_omr_mode = "per_variant" if str(omr_mode or "").strip().lower() == "per_variant" else "single_shared"

        for v_idx, variant in enumerate(valid_variants):
            if v_idx > 0:
                doc.add_page_break()
            cls._append_exam_paper_to_doc(
                doc,
                exam_title=exam_title,
                subject=subject,
                exam_code=str(variant.get("examCode") or variant.get("exam_code") or "101"),
                questions=variant["questions"],
                university=university,
                faculty=faculty,
                duration_minutes=duration_minutes,
                include_answer_key=include_answer_key,
                include_explanation=include_explanation,
                include_omr_sheet=bool(include_omr_sheet and eff_omr_mode == "per_variant"),
                exam_standard=exam_standard,
                part_numbering_mode=part_numbering_mode,
                exam_language=exam_language,
                paper_meta=paper_meta,
            )

        if include_omr_sheet and eff_omr_mode == "single_shared" and has_machine_scorable_omr(valid_variants[0]["questions"], exam_standard):
            shared_code = "" if len(valid_variants) > 1 else str(valid_variants[0].get("examCode") or valid_variants[0].get("exam_code") or "101")
            cls._append_unified_omr_sheet(
                doc=doc,
                questions=valid_variants[0]["questions"],
                university=university,
                faculty=faculty,
                subject=subject,
                exam_code=shared_code,
                exam_standard=exam_standard,
                part_numbering_mode=part_numbering_mode,
                shared_blank_code=len(valid_variants) > 1,
                is_new_page=True,
            )

        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        return buffer.getvalue()

