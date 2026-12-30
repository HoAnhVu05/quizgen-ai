# -*- coding: utf-8 -*-
"""QuizGen AI Exam PDF Exporter facade (modularized)."""

from __future__ import annotations

import io
from fpdf import FPDF
from typing import Any, Dict, List, Optional

from .blueprint_helpers import (
    has_machine_scorable_omr,
    has_multipart_omr_types,
    partition_exam_questions,
)
from .html_pdf_renderer import (
    build_variant_body_html,
    render_html_to_pdf_bytes_chromium,
    render_variants_html_document,
)
from .pdf_fpdf_doc import FPDFExamExporter
from .pdf_rl_common import (
    PYPDF_AVAILABLE,
    REPORTLAB_AVAILABLE,
    RL_A4,
    RL_MM,
    _resolve_image_stream,
    pypdf,
    rl_canvas,
)
from .pdf_rl_doc import _ReportLabDocMixin
from .pdf_rl_omr50 import _ReportLabOMR50Mixin
from .pdf_rl_omr_dyn import _ReportLabOMRDynMixin


class ReportLabExamExporter(_ReportLabOMR50Mixin, _ReportLabOMRDynMixin, _ReportLabDocMixin):
    """Dual-engine primary ReportLab A4 vector PDF exporter."""
    _font_registered: bool = False
    _font_name: str = "Helvetica"
    _FONT_NAME: str = "Helvetica"


class PDFExamExporter:
    """
    Động cơ xuất đề thi PDF chất lượng cao:
    - Ưu tiên sử dụng ReportLab (Platypus & Canvas) cho độ sắc nét và tính năng chèn hình sơ đồ tối ưu.
    - Tự động dự phòng thông minh (Fallback) sang FPDF2 nếu môi trường phát sinh ngoại lệ.
    """
    @classmethod
    def generate_omr_50_pdf(
        cls,
        university: str = "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM",
        faculty: str = "Khoa Công nghệ Thông tin",
        subject: str = "Môn học",
        exam_code: str = "101",
        questions: Optional[List[Dict[str, Any]]] = None,
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        shared_blank_code: Optional[bool] = None,
    ) -> bytes:
        if REPORTLAB_AVAILABLE:
            try:
                return ReportLabExamExporter.generate_omr_50_pdf(
                    university=university,
                    faculty=faculty,
                    subject=subject,
                    exam_code=exam_code,
                    questions=questions,
                    exam_standard=exam_standard,
                    part_numbering_mode=part_numbering_mode,
                    shared_blank_code=shared_blank_code,
                )
            except Exception as err:
                print(f"[PDF-EXPORTER] ReportLab OMR warning: {err}")

        # Fallback sang FPDF2
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=False)
        pdf.set_margins(left=10, top=10, right=10)
        font_name = FPDFExamExporter._setup_fonts(pdf)
        FPDFExamExporter.draw_omr_50_sheet(pdf, font_name, university, faculty, subject, exam_code)
        out = pdf.output()
        return bytes(out) if isinstance(out, (bytes, bytearray)) else str(out).encode("latin-1")

    @classmethod
    def _merge_pdf_byte_chunks(cls, chunks: List[bytes]) -> bytes:
        writer = pypdf.PdfWriter()
        for chunk in chunks:
            reader = pypdf.PdfReader(io.BytesIO(chunk))
            for page in reader.pages:
                writer.add_page(page)
        out = io.BytesIO()
        writer.write(out)
        out.seek(0)
        return out.getvalue()

    @classmethod
    def _generate_single_chromium_pdf(
        cls,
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
    ) -> Optional[bytes]:
        body_html = build_variant_body_html(
            exam_title=exam_title,
            subject=subject,
            exam_code=exam_code,
            questions=questions,
            university=university,
            faculty=faculty,
            duration_minutes=duration_minutes,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            resolve_stream_fn=_resolve_image_stream,
            paper_meta=paper_meta,
        )
        full_html = render_variants_html_document([body_html])
        exam_bytes = render_html_to_pdf_bytes_chromium(full_html)
        if not exam_bytes:
            return None

        preserve_order = bool((paper_meta or {}).get("customSectionOrder") or (paper_meta or {}).get("custom_section_order")) if isinstance(paper_meta, dict) else False
        _, _, ordered_qs, _, _ = partition_exam_questions(questions, exam_standard, preserve_order=preserve_order)
        if include_omr_sheet and has_machine_scorable_omr(ordered_qs, exam_standard):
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
                if PYPDF_AVAILABLE:
                    return cls._merge_pdf_byte_chunks([exam_bytes, omr_bytes])
            except Exception as err:
                print(f"[PDF-EXPORTER] Merge OMR into Chromium PDF failed: {err}")
                return exam_bytes
        return exam_bytes

    @classmethod
    def generate_multi_pdf(
        cls,
        variants: List[Dict[str, Any]],
        exam_title: str,
        subject: str,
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
        omr_mode: str = "single_shared",
    ) -> bytes:
        eff_omr_mode = "per_variant" if str(omr_mode or "").strip().lower() == "per_variant" else "single_shared"
        valid_variants = [v for v in (variants or []) if v.get("questions")]
        if not valid_variants:
            raise ValueError("Không có dữ liệu mã đề hợp lệ để xuất PDF.")
        attach_shared_omr = bool(
            include_omr_sheet
            and eff_omr_mode == "single_shared"
            and has_machine_scorable_omr(valid_variants[0]["questions"], exam_standard)
        )
        chunks: List[bytes] = []
        for variant in valid_variants:
            v_code = str(variant.get("examCode") or variant.get("exam_code") or "101")
            v_qs = variant.get("questions") or []
            chunks.append(
                cls.generate_pdf(
                    exam_title=exam_title,
                    subject=subject,
                    exam_code=v_code,
                    questions=v_qs,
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
            )
        if attach_shared_omr:
            shared_code = "" if len(valid_variants) > 1 else str(valid_variants[0].get("examCode") or valid_variants[0].get("exam_code") or "101")
            omr_bytes = cls.generate_omr_50_pdf(
                university=university,
                faculty=faculty,
                subject=subject,
                exam_code=shared_code,
                questions=valid_variants[0]["questions"],
                exam_standard=exam_standard,
                part_numbering_mode=part_numbering_mode,
                shared_blank_code=len(valid_variants) > 1,
            )
            chunks.append(omr_bytes)
        if len(chunks) == 1:
            return chunks[0]
        if PYPDF_AVAILABLE:
            return cls._merge_pdf_byte_chunks(chunks)
        return chunks[0]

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
        chromium_pdf = cls._generate_single_chromium_pdf(
            exam_title=exam_title,
            subject=subject,
            exam_code=exam_code,
            questions=questions,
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
        )
        if chromium_pdf:
            return chromium_pdf

        if REPORTLAB_AVAILABLE:
            try:
                return ReportLabExamExporter.generate_pdf(
                    exam_title=exam_title,
                    subject=subject,
                    exam_code=exam_code,
                    questions=questions,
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
                )
            except Exception:
                pass

        # Fallback sang FPDF2
        return FPDFExamExporter.generate_pdf(
            exam_title=exam_title,
            subject=subject,
            exam_code=exam_code,
            questions=questions,
            university=university,
            faculty=faculty,
            duration_minutes=duration_minutes,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
            include_omr_sheet=include_omr_sheet,
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
        )
