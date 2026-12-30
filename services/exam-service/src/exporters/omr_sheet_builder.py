# -*- coding: utf-8 -*-
"""
Đợt C3 — Unified OMR Sheet Builder (1 nguồn sự thật duy nhất cho cả PDF & Word):
- Phân tích động danh sách `questions` thực tế (không phụ thuộc cứng `exam_standard == "THPT_2025"`).
- Hỗ trợ mọi số lượng câu Trắc nghiệm A–D (50, 65, 80+ tự tràn trang 2+, không bao giờ cắt ở câu 50).
- Hỗ trợ đầy đủ Đúng/Sai 4 ý (`a-d Đ/S`) và Trả lời ngắn chuẩn 2025 (4 cột dọc `-`, `,`, `0..9`).
- Khi `exam_code=""` (`single_shared`): để trống ô Mã đề cho thí sinh tự tô.
- Xuất Word (`.docx`) bằng cách render chính PDF vector này sang PNG 250 DPI (`fitz` ưu tiên,
  fallback `pdftoppm` từ `poppler-utils`), bảo đảm Word == PDF 100%, không còn text thô `[Đ] [S]`.
"""

from __future__ import annotations

import io
import logging
import math
import os
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches

try:
    from reportlab.lib import colors as rl_colors
    from reportlab.lib.pagesizes import A4 as RL_A4
    from reportlab.lib.units import mm as RL_MM
    from reportlab.pdfgen import canvas as rl_canvas
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

try:
    from .blueprint_helpers import (
        compute_section_aware_numbers,
        detect_exam_language,
        get_question_type,
        has_machine_scorable_omr,
        partition_exam_questions,
        resolve_answer_mode,
    )
except ImportError:
    from exporters.blueprint_helpers import (
        compute_section_aware_numbers,
        detect_exam_language,
        get_question_type,
        has_machine_scorable_omr,
        partition_exam_questions,
        resolve_answer_mode,
    )

logger = logging.getLogger("quizgen.omr_sheet_builder")


try:
    from .omr_docx_renderer import (
        append_omr_pages_to_docx,
        draw_omr_fiducials as _draw_fiducials,
        draw_omr_header_and_id_boxes as _draw_header_and_id_boxes,
        render_omr_pdf_to_png_pages,
        yt_mm as _yt,
    )
except ImportError:
    from exporters.omr_docx_renderer import (
        append_omr_pages_to_docx,
        draw_omr_fiducials as _draw_fiducials,
        draw_omr_header_and_id_boxes as _draw_header_and_id_boxes,
        render_omr_pdf_to_png_pages,
        yt_mm as _yt,
    )


def build_column_major_rows(items: List[Any], cols: int) -> List[List[Tuple[int, Any]]]:
    """Arrange items vertically down columns (1..R | R+1..2R | ...) for easier OMR grading."""
    if not items or cols <= 0:
        return []
    rows = math.ceil(len(items) / cols)
    out: List[List[Tuple[int, Any]]] = []
    for r in range(rows):
        row = [(ci, items[ci * rows + r]) for ci in range(cols) if ci * rows + r < len(items)]
        if row:
            out.append(row)
    return out


def _classify_omr_items(
    questions: List[Dict[str, Any]],
    exam_standard: Optional[str],
    part_numbering_mode: str,
    subject: str,
) -> Tuple[List[Tuple[int, Dict[str, Any]]], List[Tuple[int, Dict[str, Any]]], List[Tuple[int, Dict[str, Any]]], List[Tuple[int, Dict[str, Any]]], List[Tuple[int, Dict[str, Any]]]]:
    omr_lang = detect_exam_language(questions, subject, "")
    has_mixed = any(resolve_answer_mode(q, exam_standard) != "WRITTEN" for q in questions) and any(
        resolve_answer_mode(q, exam_standard) == "WRITTEN" for q in questions
    )
    nums = compute_section_aware_numbers(
        questions,
        exam_standard=exam_standard,
        has_mixed_parts=has_mixed,
        exam_lang=omr_lang,
        part_numbering_mode=part_numbering_mode,
    )
    mcq_items, tf_items, sa_items, match_items, written_items = [], [], [], [], []
    for i, q in enumerate(questions):
        disp_n = nums[i] if i < len(nums) else (i + 1)
        q_type = get_question_type(q)
        q_mode = resolve_answer_mode(q, exam_standard)
        if q_mode == "WRITTEN":
            written_items.append((disp_n, q))
        elif q_type == "TRUE_FALSE_GROUP" or q.get("statements"):
            tf_items.append((disp_n, q))
        elif q_type == "SHORT_ANSWER":
            sa_items.append((disp_n, q))
        elif q_type == "MATCHING" or q.get("matchingPairs"):
            match_items.append((disp_n, q))
        else:
            mcq_items.append((disp_n, q))
    return mcq_items, tf_items, sa_items, match_items, written_items


def _draw_section_bar(c: Any, y_mm: float, title: str, bg_hex: str, bold_font: str) -> None:
    mm = RL_MM
    c.setFillColor(rl_colors.HexColor(bg_hex))
    c.rect(12 * mm, _yt(y_mm + 6.0), 186 * mm, 6.0 * mm, fill=1, stroke=1)
    c.setFillColor(rl_colors.black)
    c.setFont(bold_font, 7.8)
    c.drawString(14 * mm, _yt(y_mm + 4.3), title)


def _draw_short_answer_2025_block(
    c: Any,
    x_mm: float,
    y_mm: float,
    q_num: int,
    font_name: str,
    bold_font: str,
) -> None:
    """Vẽ 1 ô trả lời ngắn chuẩn THPT 2025: 4 cột dọc gồm `-`, `,`, `0..9`."""
    mm = RL_MM
    box_w = 27.0
    box_h = 46.5
    c.rect(x_mm * mm, _yt(y_mm + box_h), box_w * mm, box_h * mm, fill=0, stroke=1)
    c.setFillColor(rl_colors.HexColor("#f8fafc"))
    c.rect(x_mm * mm, _yt(y_mm + 5.2), box_w * mm, 5.2 * mm, fill=1, stroke=1)
    c.setFillColor(rl_colors.black)
    c.setFont(bold_font, 7.0)
    c.drawCentredString((x_mm + box_w / 2.0) * mm, _yt(y_mm + 3.8), f"Câu {q_num:02d}")

    col_w = box_w / 4.0
    for col in range(4):
        c.rect((x_mm + col * col_w) * mm, _yt(y_mm + 10.6), col_w * mm, 5.4 * mm, fill=0, stroke=1)

    rows = ["-", ",", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
    c.setFont(font_name, 5.4)
    for r_idx, sym in enumerate(rows):
        ry = y_mm + 13.0 + r_idx * 2.8
        for col in range(4):
            cx = (x_mm + col * col_w + col_w / 2.0) * mm
            cy = _yt(ry)
            c.circle(cx, cy, 1.12 * mm, fill=0, stroke=1)
            c.drawCentredString(cx, cy - 0.65 * mm, sym)


def build_omr_pdf_bytes(
    *,
    font_name: str = "Helvetica",
    university: str = "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM",
    faculty: str = "Khoa Công nghệ Thông tin",
    subject: str = "Môn học",
    exam_code: str = "",
    questions: Optional[List[Dict[str, Any]]] = None,
    exam_standard: Optional[str] = None,
    part_numbering_mode: str = "restart",
    shared_blank_code: Optional[bool] = None,
) -> bytes:
    """Sinh PDF Phiếu OMR động chuẩn 2025 (hỗ trợ > 50 câu MCQ, Đúng/Sai, Trả lời ngắn 4 cột)."""
    if not REPORTLAB_AVAILABLE:
        raise RuntimeError("ReportLab chưa sẵn sàng để sinh phiếu OMR.")
    bold_font = f"{font_name}-Bold" if font_name != "Helvetica" else "Helvetica-Bold"
    italic_font = f"{font_name}-Italic" if font_name != "Helvetica" else "Helvetica-Oblique"

    is_shared = (not str(exam_code or "").strip()) if shared_blank_code is None else bool(shared_blank_code)
    raw_qs = list(questions or [])
    ordered_qs: List[Dict[str, Any]] = []
    if raw_qs:
        _, _, ordered_qs, _, _ = partition_exam_questions(raw_qs, exam_standard)
    mcq_items, tf_items, sa_items, match_items, written_items = (
        _classify_omr_items(ordered_qs, exam_standard, part_numbering_mode, subject)
        if ordered_qs
        else ([(i, {}) for i in range(1, 51)], [], [], [], [])
    )
    if not (mcq_items or tf_items or sa_items or match_items):
        mcq_items = [(i, {}) for i in range(1, 51)]

    is_2025 = bool(tf_items or sa_items or match_items)
    total_omr = len(mcq_items) + len(tf_items) + len(sa_items) + len(match_items)
    subtitle = (
        f"CHUẨN BỘ GD&ĐT 2025 — {total_omr} CÂU OMR"
        if is_2025
        else f"MẪU TRẮC NGHIỆM A–D ({len(mcq_items)} CÂU)"
    )
    subtitle += " — PHIẾU DÙNG CHUNG (THÍ SINH TỰ TÔ MÃ ĐỀ)" if is_shared else f" — MÃ ĐỀ {exam_code}"

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=RL_A4)
    page_num = 1
    _draw_header_and_id_boxes(c, font_name, university, faculty, subject, exam_code, subtitle, is_shared)
    y_cursor = 94.0

    def _finish_page_footer() -> None:
        tag = "SHARED" if is_shared else str(exam_code).strip()
        c.setFont(italic_font, 6.8)
        c.drawCentredString(
            105 * RL_MM,
            _yt(289.5),
            f"Mã nhận dạng OMR: *OMR-{'2025' if is_2025 else 'ABCD'}-{tag}* | Trang {page_num}",
        )

    def _ensure_space(needed_mm: float) -> None:
        nonlocal y_cursor, page_num
        if y_cursor + needed_mm > 281.0:
            _finish_page_footer()
            c.showPage()
            page_num += 1
            _draw_fiducials(c)
            c.setFont(bold_font, 8.2)
            c.drawString(12 * RL_MM, _yt(14), f"PHIẾU TRẢ LỜI TRẮC NGHIỆM (TIẾP THEO — TRANG {page_num}) — {subject}")
            y_cursor = 20.0

    # PHẦN I — Trắc nghiệm A–D (4 cột gọn khi nhiều câu, tự tràn trang cho 51–80+ câu)
    if mcq_items:
        _ensure_space(16)
        _draw_section_bar(c, y_cursor, f"PHẦN I — TRẮC NGHIỆM NHIỀU LỰA CHỌN ({len(mcq_items)} CÂU: TÔ A / B / C / D)", "#e2e8f0", bold_font)
        y_cursor += 7.8
        cols_per_row = 4 if len(mcq_items) > 36 else 3
        col_span = 186.0 / cols_per_row
        bubble_step = 7.4 if cols_per_row == 4 else 9.5
        label_off = 14.2 if cols_per_row == 4 else 18.0
        row_step = 6.4
        offset = 0
        while offset < len(mcq_items):
            avail_rows = max(1, int((281.0 - y_cursor) // row_step))
            block = mcq_items[offset:offset + avail_rows * cols_per_row]
            for row_slice in build_column_major_rows(block, cols_per_row):
                for ci, (q_num, _q) in row_slice:
                    bx = 13.0 + ci * col_span
                    c.setFont(bold_font, 7.2 if cols_per_row == 4 else 7.6)
                    c.drawString(bx * RL_MM, _yt(y_cursor + 4.3), f"{q_num:02d}.")
                    for oi, lbl in enumerate(("A", "B", "C", "D")):
                        cx = (bx + label_off + oi * bubble_step) * RL_MM
                        cy = _yt(y_cursor + 3.4)
                        c.circle(cx, cy, 2.05 * RL_MM, fill=0, stroke=1)
                        c.setFont(font_name, 6.2)
                        c.drawCentredString(cx, cy - 0.78 * RL_MM, lbl)
                y_cursor += row_step
            offset += len(block)
            if offset < len(mcq_items):
                _ensure_space(999.0)
        y_cursor += 3.0

    # PHẦN II — Đúng/Sai 4 ý (a-d Đ/S)
    if tf_items:
        _ensure_space(20)
        _draw_section_bar(c, y_cursor, f"PHẦN II — TRẮC NGHIỆM ĐÚNG / SAI ({len(tf_items)} CÂU: MỖI Ý a, b, c, d TÔ Đ HOẶC S)", "#d1fae5", bold_font)
        y_cursor += 7.5
        for q_num, q_obj in tf_items:
            _ensure_space(9.6)
            c.rect(12 * RL_MM, _yt(y_cursor + 8.0), 186 * RL_MM, 8.0 * RL_MM, fill=0, stroke=1)
            c.setFont(bold_font, 7.8)
            c.drawString(14 * RL_MM, _yt(y_cursor + 5.0), f"Câu {q_num:02d}:")
            stmts = q_obj.get("statements") or [{"label": "a"}, {"label": "b"}, {"label": "c"}, {"label": "d"}]
            for si, st in enumerate(stmts[:4]):
                sx = 34.0 + si * 41.0
                lbl_s = st.get("label") or chr(97 + si)
                c.setFont(bold_font, 7.4)
                c.drawString(sx * RL_MM, _yt(y_cursor + 5.0), f"{lbl_s})")
                for bi, b_lbl in enumerate(("Đ", "S")):
                    cx = (sx + 10.0 + bi * 9.0) * RL_MM
                    cy = _yt(y_cursor + 4.0)
                    c.circle(cx, cy, 2.25 * RL_MM, fill=0, stroke=1)
                    c.setFont(font_name, 6.8)
                    c.drawCentredString(cx, cy - 0.8 * RL_MM, b_lbl)
            y_cursor += 8.8
        y_cursor += 3.0

    # PHẦN III — Trả lời ngắn chuẩn THPT 2025 (4 cột -, , 0..9)
    if sa_items:
        _ensure_space(56)
        _draw_section_bar(c, y_cursor, f"PHẦN III — TRẢ LỜI NGẮN CHUẨN 2025 ({len(sa_items)} CÂU: TÔ CỘT -, ,, 0–9)", "#fef3c7", bold_font)
        y_cursor += 8.0
        sa_cols = 6
        sa_gap = (186.0 - sa_cols * 27.0) / max(1, sa_cols - 1)
        for row_start in range(0, len(sa_items), sa_cols):
            _ensure_space(49.0)
            row_slice = sa_items[row_start:row_start + sa_cols]
            for ci, (q_num, _q) in enumerate(row_slice):
                _draw_short_answer_2025_block(c, 12.0 + ci * (27.0 + sa_gap), y_cursor, q_num, font_name, bold_font)
            y_cursor += 49.5
        y_cursor += 2.0

    # PHẦN IV — Ghép đôi (nếu có)
    if match_items:
        _ensure_space(18)
        _draw_section_bar(c, y_cursor, f"PHẦN GHÉP ĐÔI CỘT A – CỘT B ({len(match_items)} CÂU)", "#cffafe", bold_font)
        y_cursor += 7.5
        for q_num, q_obj in match_items:
            _ensure_space(9.6)
            c.rect(12 * RL_MM, _yt(y_cursor + 8.0), 186 * RL_MM, 8.0 * RL_MM, fill=0, stroke=1)
            c.setFont(bold_font, 7.8)
            c.drawString(14 * RL_MM, _yt(y_cursor + 5.0), f"Câu {q_num:02d}:")
            p_len = min(len(q_obj.get("matchingPairs") or []) or 4, 4)
            for pi in range(p_len):
                px = 34.0 + pi * 41.0
                c.setFont(bold_font, 7.1)
                c.drawString(px * RL_MM, _yt(y_cursor + 5.0), f"{pi + 1}-")
                for oi, lbl in enumerate(("A", "B", "C", "D")):
                    cx = (px + 8.0 + oi * 6.8) * RL_MM
                    cy = _yt(y_cursor + 4.0)
                    c.circle(cx, cy, 1.8 * RL_MM, fill=0, stroke=1)
                    c.setFont(font_name, 5.9)
                    c.drawCentredString(cx, cy - 0.7 * RL_MM, lbl)
            y_cursor += 8.8
        y_cursor += 3.0

    if written_items:
        _ensure_space(11)
        _draw_section_bar(
            c,
            y_cursor,
            f"LƯU Ý: {len(written_items)} câu Tự luận / Làm giấy thí sinh trình bày trực tiếp trên giấy thi — KHÔNG tô OMR.",
            "#f1f5f9",
            bold_font,
        )
        y_cursor += 8.0

    _finish_page_footer()
    c.showPage()
    c.save()
    buf.seek(0)
    return buf.getvalue()


try:
    from .omr_docx_renderer import append_omr_pages_to_docx, render_omr_pdf_to_png_pages
except ImportError:
    from exporters.omr_docx_renderer import append_omr_pages_to_docx, render_omr_pdf_to_png_pages

__all__ = [
    "REPORTLAB_AVAILABLE",
    "append_omr_pages_to_docx",
    "build_omr_docx_bytes",
    "build_omr_pdf_bytes",
    "render_omr_pdf_to_png_pages",
]


def build_omr_docx_bytes(
    *,
    font_name: str = "Helvetica",
    university: str = "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM",
    faculty: str = "Khoa Công nghệ Thông tin",
    subject: str = "Môn học",
    exam_code: str = "",
    questions: Optional[List[Dict[str, Any]]] = None,
    exam_standard: Optional[str] = None,
    part_numbering_mode: str = "restart",
    shared_blank_code: Optional[bool] = None,
    dpi: int = 250,
) -> bytes:
    pdf_bytes = build_omr_pdf_bytes(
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
    doc = Document()
    for sec in doc.sections:
        sec.page_width = Inches(8.27)
        sec.page_height = Inches(11.69)
        sec.top_margin = Inches(0.25)
        sec.bottom_margin = Inches(0.25)
        sec.left_margin = Inches(0.35)
        sec.right_margin = Inches(0.35)
    append_omr_pages_to_docx(doc, pdf_bytes, is_new_page=False, dpi=dpi)
    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out.getvalue()
