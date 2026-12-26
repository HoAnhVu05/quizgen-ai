# -*- coding: utf-8 -*-
"""
Đợt C3 — Renderer PNG -> DOCX cho Phiếu OMR (tách từ `omr_sheet_builder.py` để giữ mỗi file < 400 dòng).
Ưu tiên PyMuPDF (`fitz`), fallback `pdftoppm` (`poppler-utils`), bảo đảm Word == PDF 100%.
"""

from __future__ import annotations

import io
import logging
import os
import shutil
import subprocess
import tempfile
from typing import Any, List

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches

try:
    from reportlab.lib import colors as rl_colors
    from reportlab.lib.units import mm as RL_MM
except ImportError:
    rl_colors = None
    RL_MM = 1.0

logger = logging.getLogger("quizgen.omr_docx_renderer")


def yt_mm(y_mm: float) -> float:
    return (297.0 - y_mm) * RL_MM


def draw_omr_fiducials(c: Any) -> None:
    mm = RL_MM
    c.setFillColor(rl_colors.black)
    for x_mm, y_mm in ((8, 11.5), (194, 11.5), (8, 288.5), (194, 288.5)):
        c.rect(x_mm * mm, yt_mm(y_mm), 8 * mm, 3.5 * mm, fill=1, stroke=0)


def draw_omr_header_and_id_boxes(
    c: Any,
    font_name: str,
    university: str,
    faculty: str,
    subject: str,
    exam_code: str,
    subtitle: str,
    shared_blank_code: bool,
) -> None:
    mm = RL_MM
    bold_font = f"{font_name}-Bold" if font_name != "Helvetica" else "Helvetica-Bold"
    italic_font = f"{font_name}-Italic" if font_name != "Helvetica" else "Helvetica-Oblique"

    draw_omr_fiducials(c)
    c.setFont(bold_font, 10)
    c.drawString(12 * mm, yt_mm(14), (university or "TRƯỜNG ĐẠI HỌC").upper()[:58])
    c.setFont(font_name, 7.8)
    c.drawRightString(198 * mm, yt_mm(14), "HỘI ĐỒNG KHẢO THÍ & ĐẢM BẢO CHẤT LƯỢNG")
    c.setFont(bold_font, 13)
    c.drawCentredString(105 * mm, yt_mm(21), "PHIẾU TRẢ LỜI TRẮC NGHIỆM")
    c.setFont(italic_font, 7.8)
    c.drawCentredString(105 * mm, yt_mm(25.2), subtitle)

    c.setStrokeColor(rl_colors.HexColor("#334155"))
    c.setLineWidth(0.75)
    c.rect(12 * mm, yt_mm(80), 112 * mm, 51 * mm, fill=0, stroke=1)
    c.setFont(bold_font, 8.2)
    c.drawString(14 * mm, yt_mm(33.5), "THÔNG TIN THÍ SINH (Ghi bằng bút mực):")
    fields = [
        ("Họ và tên thí sinh:", "........................................................................."),
        ("Ngày sinh:", "....../....../..........    Giới tính:  Nam [ ]  Nữ [ ]"),
        ("Lớp / Phòng thi:", ".................................   Số bàn: ................."),
        ("Môn thi:", f"{subject} ({faculty})"),
        ("Giám thị 1:", "......................   Giám thị 2: ......................"),
    ]
    y_cur = 39.5
    max_w = 75 * mm
    for lbl, val in fields:
        c.setFont(bold_font, 7.6)
        c.drawString(14 * mm, yt_mm(y_cur), lbl)
        c.setFont(font_name, 7.6)
        txt = str(val)
        if c.stringWidth(txt, font_name, 7.6) > max_w:
            while txt and c.stringWidth(txt + "...", font_name, 7.6) > max_w:
                txt = txt[:-1].rstrip()
            txt += "..."
        c.drawString(45 * mm, yt_mm(y_cur), txt)
        y_cur += 6.2

    c.rect(128 * mm, yt_mm(80), 42 * mm, 51 * mm, fill=0, stroke=1)
    c.setFont(bold_font, 7.8)
    c.drawCentredString(149 * mm, yt_mm(33.5), "SỐ BÁO DANH")
    sbd_w = 42.0 / 6.0
    for col in range(6):
        c.rect((128 + col * sbd_w) * mm, yt_mm(39.5), sbd_w * mm, 5.5 * mm, fill=0, stroke=1)
    c.setFont(font_name, 6.2)
    for r in range(10):
        ry = 42.0 + r * 3.7
        for col in range(6):
            cx = (128 + col * sbd_w + sbd_w / 2.0) * mm
            cy = yt_mm(ry)
            c.circle(cx, cy, 1.45 * mm, fill=0, stroke=1)
            c.drawCentredString(cx, cy - 0.85 * mm, str(r))

    c.rect(173 * mm, yt_mm(80), 25 * mm, 51 * mm, fill=0, stroke=1)
    c.setFont(bold_font, 7.8)
    c.drawCentredString(185.5 * mm, yt_mm(33.5), "MÃ ĐỀ")
    code_w = 25.0 / 3.0
    code_str = "" if shared_blank_code else str(exam_code or "").strip().zfill(3)[-3:]
    for col in range(3):
        c.rect((173 + col * code_w) * mm, yt_mm(39.5), code_w * mm, 5.5 * mm, fill=0, stroke=1)
        if code_str:
            c.setFont(bold_font, 8)
            c.drawCentredString((173 + col * code_w + code_w / 2.0) * mm, yt_mm(38.0), code_str[col])
    c.setFont(font_name, 6.2)
    for r in range(10):
        ry = 42.0 + r * 3.7
        for col in range(3):
            cx = (173 + col * code_w + code_w / 2.0) * mm
            cy = yt_mm(ry)
            if code_str and str(r) == code_str[col]:
                c.setFillColor(rl_colors.HexColor("#cbd5e1"))
                c.circle(cx, cy, 1.45 * mm, fill=1, stroke=1)
                c.setFillColor(rl_colors.black)
            else:
                c.circle(cx, cy, 1.45 * mm, fill=0, stroke=1)
            c.drawCentredString(cx, cy - 0.85 * mm, str(r))

    c.rect(12 * mm, yt_mm(90), 186 * mm, 7.5 * mm, fill=0, stroke=1)
    c.setFont(bold_font, 7.1)
    c.drawString(
        14 * mm,
        yt_mm(87.0),
        "HƯỚNG DẪN: Dùng bút chì 2B tô kín (●) toàn bộ ô tròn. Mỗi câu chỉ chọn đúng theo yêu cầu của từng Phần.",
    )


def render_omr_pdf_to_png_pages(pdf_bytes: bytes, dpi: int = 250) -> List[bytes]:
    """Render từng trang PDF OMR sang PNG sắc nét (ưu tiên PyMuPDF `fitz`, fallback `pdftoppm`)."""
    if not pdf_bytes:
        return []
    try:
        import fitz  # type: ignore
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        try:
            scale = float(dpi) / 72.0
            mat = fitz.Matrix(scale, scale)
            return [page.get_pixmap(matrix=mat, alpha=False).tobytes("png") for page in doc]
        finally:
            doc.close()
    except Exception as exc:
        logger.debug("[OMR] PyMuPDF render unavailable, falling back to pdftoppm: %s", exc)

    pdftoppm_bin = shutil.which("pdftoppm")
    if not pdftoppm_bin:
        return []
    tmp_dir = tempfile.mkdtemp(prefix="omr_png_")
    try:
        pdf_path = os.path.join(tmp_dir, "omr.pdf")
        out_prefix = os.path.join(tmp_dir, "page")
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)
        subprocess.run(
            [pdftoppm_bin, "-png", "-r", str(int(dpi)), pdf_path, out_prefix],
            check=True,
            timeout=30,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        pages = sorted(p for p in os.listdir(tmp_dir) if p.startswith("page-") and p.endswith(".png"))
        out: List[bytes] = []
        for fname in pages:
            with open(os.path.join(tmp_dir, fname), "rb") as img_f:
                out.append(img_f.read())
        return out
    except Exception as exc:
        logger.warning("[OMR] pdftoppm render failed: %s", exc)
        return []
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def append_omr_pages_to_docx(
    doc: Document,
    pdf_bytes: bytes,
    *,
    is_new_page: bool = True,
    dpi: int = 250,
) -> int:
    """Chèn từng trang PNG OMR (render từ PDF vector) tràn sạch khổ A4 vào cuối tài liệu Word."""
    png_pages = render_omr_pdf_to_png_pages(pdf_bytes, dpi=dpi)
    if not png_pages:
        raise RuntimeError("Không thể render ảnh PNG OMR (cả PyMuPDF lẫn pdftoppm đều không khả dụng).")
    for idx, png_bytes in enumerate(png_pages):
        if is_new_page or idx > 0:
            doc.add_page_break()
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Inches(0)
        p.paragraph_format.space_after = Inches(0)
        run = p.add_run()
        run.add_picture(io.BytesIO(png_bytes), width=Inches(7.05))
    return len(png_pages)
