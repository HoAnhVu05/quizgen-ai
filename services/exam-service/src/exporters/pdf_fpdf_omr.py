# -*- coding: utf-8 -*-
"""FPDF2 font setup and 50-question OMR sheet mixin."""

from __future__ import annotations

import os
import unicodedata
from fpdf import FPDF


class _FPDFOMRMixin:
    @classmethod
    def _setup_fonts(cls, pdf: FPDF) -> str:
        possible_font_paths = [
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf", "DejaVu"),
            ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf", "Liberation"),
            ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/ariali.ttf", "C:/Windows/Fonts/arialbi.ttf", "ArialCustom"),
            ("C:/Windows/Fonts/tahoma.ttf", "C:/Windows/Fonts/tahomabd.ttf", "C:/Windows/Fonts/tahoma.ttf", "C:/Windows/Fonts/tahomabd.ttf", "TahomaCustom"),
        ]
        for reg_path, bold_path, italic_path, bi_path, font_family in possible_font_paths:
            if os.path.exists(reg_path):
                try:
                    pdf.add_font(font_family, "", reg_path)
                    b_file = bold_path if os.path.exists(bold_path) else reg_path
                    i_file = italic_path if os.path.exists(italic_path) else reg_path
                    bi_file = bi_path if os.path.exists(bi_path) else b_file
                    pdf.add_font(font_family, "B", b_file)
                    pdf.add_font(font_family, "I", i_file)
                    pdf.add_font(font_family, "BI", bi_file)
                    return font_family
                except Exception:
                    continue
        return "Helvetica"

    @classmethod
    def _set_font_safe(cls, pdf: FPDF, font_name: str, style: str, size: float):
        try:
            pdf.set_font(font_name, style, size)
        except Exception:
            try:
                pdf.set_font(font_name, "", size)
            except Exception:
                fallback_style = style if style in ("", "B", "I") else ""
                pdf.set_font("Helvetica", fallback_style, size)

    @classmethod
    def _sanitize_text(cls, text: str, font_name: str) -> str:
        if font_name in ("Helvetica", "Times", "Courier"):
            text = unicodedata.normalize("NFKD", text)
            return "".join([c for c in text if not unicodedata.combining(c)]).encode("ascii", "ignore").decode("ascii")
        return text

    @classmethod
    def draw_omr_50_sheet(cls, pdf: FPDF, font_name: str, university: str, faculty: str, subject: str, exam_code: str):
        pdf.add_page()
        pdf.set_fill_color(0, 0, 0)
        pdf.rect(8, 8, 8, 3.5, "F")
        pdf.rect(194, 8, 8, 3.5, "F")
        pdf.rect(8, 285, 8, 3.5, "F")
        pdf.rect(194, 285, 8, 3.5, "F")

        cls._set_font_safe(pdf, font_name, "B", 10)
        pdf.set_xy(12, 13)
        pdf.cell(108, 4.5, cls._sanitize_text(university.upper(), font_name), ln=0, align="L")
        cls._set_font_safe(pdf, font_name, "", 8)
        pdf.cell(78, 4.5, cls._sanitize_text("HỘI ĐỒNG KHẢO THÍ & BẢO ĐẢM CHẤT LƯỢNG", font_name), ln=1, align="R")

        cls._set_font_safe(pdf, font_name, "B", 13)
        pdf.cell(186, 6.5, cls._sanitize_text("PHIẾU TRẢ LỜI TRẮC NGHIỆM", font_name), ln=1, align="C")
        cls._set_font_safe(pdf, font_name, "I", 8)
        pdf.cell(186, 4, cls._sanitize_text("CHUẨN 50 CÂU THI ĐẠI HỌC VÀ KHẢO THÍ CHUẨN HÓA", font_name), ln=1, align="C")

        pdf.set_draw_color(60, 60, 60)
        pdf.set_line_width(0.3)
        pdf.rect(12, 29, 112, 51)
        pdf.set_xy(14, 30.5)
        cls._set_font_safe(pdf, font_name, "B", 8.5)
        pdf.cell(108, 4, cls._sanitize_text("THÔNG TIN THÍ SINH (Ghi bằng bút mực):", font_name), ln=1)

        cls._set_font_safe(pdf, font_name, "", 8)
        fields = [
            ("Họ và tên thí sinh:", "................................................................................"),
            ("Ngày sinh:", "....../....../...........     Giới tính:   Nam [  ]   Nữ [  ]"),
            ("Lớp / Phòng thi:", "....................................    Số bàn: ..................."),
            ("Môn thi:", cls._sanitize_text(f"{subject} ({faculty})", font_name)),
            ("Chữ ký Giám thị 1:", ".........................   Chữ ký Giám thị 2: .........................")
        ]
        curr_y = 35.5
        max_w_fpdf = 74.0  # Giới hạn chiều rộng chữ tối đa 74mm (14 + 32 + 74 = 120mm < 128mm)
        for label, val in fields:
            pdf.set_xy(14, curr_y)
            cls._set_font_safe(pdf, font_name, "B", 7.8)
            pdf.cell(32, 4, cls._sanitize_text(label, font_name), ln=0)
            cls._set_font_safe(pdf, font_name, "", 7.8)
            render_val = str(val)
            if pdf.get_string_width(render_val) > max_w_fpdf:
                while render_val and pdf.get_string_width(render_val + "...") > max_w_fpdf:
                    render_val = render_val[:-1].rstrip()
                render_val = render_val + "..."
            pdf.cell(74, 4, render_val, ln=1)
            curr_y += 5.8

        pdf.rect(128, 29, 42, 51)
        pdf.set_xy(128, 29.5)
        cls._set_font_safe(pdf, font_name, "B", 8)
        pdf.cell(42, 4, cls._sanitize_text("SỐ BÁO DANH", font_name), ln=1, align="C")
        sbd_col_w = 42.0 / 6.0
        for c in range(6):
            pdf.rect(128 + c * sbd_col_w, 34, sbd_col_w, 5.5)

        cls._set_font_safe(pdf, font_name, "", 6.5)
        for r in range(10):
            row_y = 41.5 + r * 3.7
            for c in range(6):
                cx = 128 + c * sbd_col_w + sbd_col_w / 2.0
                pdf.circle(cx, row_y, 1.5, style="D")
                pdf.set_xy(cx - 1.5, row_y - 1.5)
                pdf.cell(3.0, 3.0, str(r), align="C")

        pdf.rect(173, 29, 25, 51)
        pdf.set_xy(173, 29.5)
        cls._set_font_safe(pdf, font_name, "B", 8)
        pdf.cell(25, 4, cls._sanitize_text("MÃ ĐỀ", font_name), ln=1, align="C")

        code_col_w = 25.0 / 3.0
        code_str = str(exam_code).zfill(3)[-3:]
        for c in range(3):
            pdf.rect(173 + c * code_col_w, 34, code_col_w, 5.5)
            pdf.set_xy(173 + c * code_col_w, 34)
            cls._set_font_safe(pdf, font_name, "B", 8)
            pdf.cell(code_col_w, 5.5, code_str[c], align="C")

        cls._set_font_safe(pdf, font_name, "", 6.5)
        for r in range(10):
            row_y = 41.5 + r * 3.7
            for c in range(3):
                cx = 173 + c * code_col_w + code_col_w / 2.0
                is_selected = (str(r) == code_str[c])
                if is_selected:
                    pdf.set_fill_color(220, 225, 235)
                    pdf.circle(cx, row_y, 1.5, style="FD")
                else:
                    pdf.circle(cx, row_y, 1.5, style="D")
                pdf.set_xy(cx - 1.5, row_y - 1.5)
                pdf.cell(3.0, 3.0, str(r), align="C")

        pdf.set_draw_color(100, 100, 100)
        pdf.rect(12, 82, 186, 9)
        pdf.set_xy(14, 83)
        cls._set_font_safe(pdf, font_name, "B", 7.5)
        pdf.cell(182, 3.5, cls._sanitize_text("HƯỚNG DẪN TÔ ĐÁP ÁN: Dùng bút chì 2B tô kín vòng tròn đáp án được chọn.", font_name), ln=1)

        cols_config = [(12, 1, 25), (108, 26, 50)]
        labels = ["A", "B", "C", "D"]
        for col_x, start_q, end_q in cols_config:
            pdf.rect(col_x, 93, 90.0, 185)
            pdf.set_fill_color(230, 238, 250)
            pdf.rect(col_x, 93, 90.0, 6, "F")
            pdf.line(col_x, 99, col_x + 90.0, 99)

            cls._set_font_safe(pdf, font_name, "B", 8)
            pdf.set_xy(col_x + 2, 93.5)
            pdf.cell(16, 5, "CÂU", align="C")
            pdf.cell(18, 5, "A", align="C")
            pdf.cell(18, 5, "B", align="C")
            pdf.cell(18, 5, "C", align="C")
            pdf.cell(18, 5, "D", align="C")

            row_h = 7.1
            for q_idx in range(start_q, end_q + 1):
                i = q_idx - start_q
                row_y = 99 + i * row_h
                if (i // 5) % 2 == 1:
                    pdf.set_fill_color(248, 250, 253)
                    pdf.rect(col_x + 0.3, row_y, 89.4, row_h, "F")
                pdf.line(col_x, row_y + row_h, col_x + 90.0, row_y + row_h)
                cls._set_font_safe(pdf, font_name, "B", 8)
                pdf.set_xy(col_x + 2, row_y + 1)
                pdf.cell(16, 5, f"{q_idx:02d}.", align="C")

                bubble_centers = [col_x + 27, col_x + 45, col_x + 63, col_x + 81]
                cls._set_font_safe(pdf, font_name, "", 7)
                for opt_idx in range(4):
                    bx = bubble_centers[opt_idx]
                    by = row_y + 3.5
                    pdf.circle(bx, by, 2.4, style="D")
                    pdf.set_xy(bx - 2.4, by - 2.4)
                    pdf.cell(4.8, 4.8, labels[opt_idx], align="C")

        cls._set_font_safe(pdf, font_name, "I", 7)
        pdf.set_xy(12, 281)
        pdf.cell(186, 4, cls._sanitize_text(f"Mã nhận dạng OMR: *OMR-50-VN-{exam_code}* | Thí sinh giữ phiếu phẳng.", font_name), ln=1, align="C")
