# -*- coding: utf-8 -*-
"""ReportLab font setup and 50-question OMR bubble sheet canvas."""

from __future__ import annotations

import os
from typing import Any, Optional

from .pdf_rl_common import REPORTLAB_AVAILABLE, RL_MM, TTFont, pdfmetrics, rl_canvas, rl_colors


class _ReportLabOMR50Mixin:
    _FONT_NAME: str = "Helvetica"

    @classmethod
    def setup_fonts(cls) -> str:
        """Đăng ký font Unicode hỗ trợ tiếng Việt trong ReportLab."""
        if cls._font_registered:
            return cls._active_font

        font_candidates = [
            ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/ariali.ttf", "C:/Windows/Fonts/arialbi.ttf", "ArialUnicode"),
            ("C:/Windows/Fonts/tahoma.ttf", "C:/Windows/Fonts/tahomabd.ttf", None, None, "TahomaUnicode"),
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf", "DejaVuUnicode"),
            ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf", "LiberationUnicode")
        ]

        for reg, bold, italic, bolditalic, name in font_candidates:
            if os.path.exists(reg):
                try:
                    pdfmetrics.registerFont(TTFont(name, reg))
                    b_file = bold if bold and os.path.exists(bold) else reg
                    i_file = italic if italic and os.path.exists(italic) else reg
                    bi_file = bolditalic if bolditalic and os.path.exists(bolditalic) else b_file

                    pdfmetrics.registerFont(TTFont(f"{name}-Bold", b_file))
                    pdfmetrics.registerFont(TTFont(f"{name}-Italic", i_file))
                    pdfmetrics.registerFont(TTFont(f"{name}-BoldItalic", bi_file))
                    cls._font_registered = True
                    cls._active_font = name
                    return name
                except Exception:
                    continue

        cls._active_font = "Helvetica"
        return "Helvetica"

    @classmethod
    def draw_omr_50_canvas(
        cls,
        c: rl_canvas.Canvas,
        font_name: str,
        university: str = "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM",
        faculty: str = "Khoa Công nghệ Thông tin",
        subject: str = "Môn học",
        exam_code: str = "101"
    ):
        """
        Vẽ Phiếu trả lời trắc nghiệm OMR 50 câu chuẩn khảo thí thi đại học bằng ReportLab Canvas.
        Khổ A4 (210mm x 297mm). Sử dụng hệ quy chiếu top-down chuẩn khảo thí.
        """
        mm = RL_MM

        def yt(y_mm: float) -> float:
            """Chuyển đổi tọa độ Y từ trên xuống thành tọa độ ReportLab Canvas từ dưới lên."""
            return (297.0 - y_mm) * mm

        # 1. 4 Điểm định vị quang học (Corner Registration Marks)
        c.setFillColor(rl_colors.black)
        c.rect(8 * mm, yt(8 + 3.5), 8 * mm, 3.5 * mm, fill=1, stroke=0)       # Top-Left
        c.rect(194 * mm, yt(8 + 3.5), 8 * mm, 3.5 * mm, fill=1, stroke=0)     # Top-Right
        c.rect(8 * mm, yt(285 + 3.5), 8 * mm, 3.5 * mm, fill=1, stroke=0)     # Bottom-Left
        c.rect(194 * mm, yt(285 + 3.5), 8 * mm, 3.5 * mm, fill=1, stroke=0)   # Bottom-Right

        # 2. Tiêu đề phiếu
        bold_font = f"{font_name}-Bold" if font_name != "Helvetica" else "Helvetica-Bold"
        italic_font = f"{font_name}-Italic" if font_name != "Helvetica" else "Helvetica-Oblique"

        c.setFont(bold_font, 10)
        c.drawString(12 * mm, yt(14), university.upper())
        c.setFont(font_name, 8)
        c.drawRightString(198 * mm, yt(14), "HỘI ĐỒNG KHẢO THÍ & BẢO ĐẢM CHẤT LƯỢNG")

        c.setFont(bold_font, 13)
        c.drawCentredString(105 * mm, yt(21), "PHIẾU TRẢ LỜI TRẮC NGHIỆM")
        c.setFont(italic_font, 8)
        c.drawCentredString(105 * mm, yt(25), "CHUẨN 50 CÂU THI ĐẠI HỌC VÀ KHẢO THÍ CHUẨN HÓA")

        # 3. Khung Thông tin cá nhân & Số báo danh & Mã đề (y = 29 đến 80 mm)
        c.setStrokeColor(rl_colors.HexColor("#334155"))
        c.setLineWidth(0.8)

        # 3.1 Khung Thông tin Thí sinh
        c.rect(12 * mm, yt(29 + 51), 112 * mm, 51 * mm, fill=0, stroke=1)
        c.setFont(bold_font, 8.5)
        c.drawString(14 * mm, yt(33.5), "THÔNG TIN THÍ SINH (Ghi bằng bút mực):")

        fields = [
            ("Họ và tên thí sinh:", "................................................................................"),
            ("Ngày sinh:", "....../....../...........     Giới tính:   Nam [  ]   Nữ [  ]"),
            ("Lớp / Phòng thi:", "....................................    Số bàn: ..................."),
            ("Môn thi:", f"{subject} ({faculty})"),
            ("Chữ ký Giám thị 1:", ".........................   Chữ ký Giám thị 2: .........................")
        ]
        curr_y = 39.0
        max_val_w = (121 - 45) * mm  # Giới hạn chiều rộng chữ tối đa 76mm để tuyệt đối không tràn qua khung SBD (x = 128mm)
        for lbl, val in fields:
            c.setFont(bold_font, 7.8)
            c.drawString(14 * mm, yt(curr_y), lbl)
            c.setFont(font_name, 7.8)
            # Tự động cắt bớt kèm dấu ... nếu tên môn thi hoặc văn bản quá dài, chống đè lên khung Số báo danh
            render_val = str(val)
            if c.stringWidth(render_val, font_name, 7.8) > max_val_w:
                while render_val and c.stringWidth(render_val + "...", font_name, 7.8) > max_val_w:
                    render_val = render_val[:-1].rstrip()
                render_val = render_val + "..."
            c.drawString(45 * mm, yt(curr_y), render_val)
            curr_y += 6.0

        # 3.2 Khung Số báo danh (SBD 6 cột x 10 hàng)
        c.rect(128 * mm, yt(29 + 51), 42 * mm, 51 * mm, fill=0, stroke=1)
        c.setFont(bold_font, 8)
        c.drawCentredString(149 * mm, yt(33.5), "SỐ BÁO DANH")

        sbd_col_w = 42.0 / 6.0
        for col in range(6):
            c.rect((128 + col * sbd_col_w) * mm, yt(34 + 5.5), sbd_col_w * mm, 5.5 * mm, fill=0, stroke=1)

        c.setFont(font_name, 6.5)
        for r in range(10):
            row_y = 42.0 + r * 3.7
            for col in range(6):
                cx = (128 + col * sbd_col_w + sbd_col_w / 2.0) * mm
                cy = yt(row_y)
                c.circle(cx, cy, 1.5 * mm, fill=0, stroke=1)
                c.drawCentredString(cx, cy - 0.9 * mm, str(r))

        # 3.3 Khung Mã đề thi (3 cột x 10 hàng)
        c.rect(173 * mm, yt(29 + 51), 25 * mm, 51 * mm, fill=0, stroke=1)
        c.setFont(bold_font, 8)
        c.drawCentredString(185.5 * mm, yt(33.5), "MÃ ĐỀ")

        code_col_w = 25.0 / 3.0
        code_str = str(exam_code).zfill(3)[-3:]
        for col in range(3):
            c.rect((173 + col * code_col_w) * mm, yt(34 + 5.5), code_col_w * mm, 5.5 * mm, fill=0, stroke=1)
            c.setFont(bold_font, 8)
            c.drawCentredString((173 + col * code_col_w + code_col_w / 2.0) * mm, yt(38), code_str[col])

        c.setFont(font_name, 6.5)
        for r in range(10):
            row_y = 42.0 + r * 3.7
            for col in range(3):
                cx = (173 + col * code_col_w + code_col_w / 2.0) * mm
                cy = yt(row_y)
                is_selected = (str(r) == code_str[col])
                if is_selected:
                    c.setFillColor(rl_colors.HexColor("#cbd5e1"))
                    c.circle(cx, cy, 1.5 * mm, fill=1, stroke=1)
                    c.setFillColor(rl_colors.black)
                else:
                    c.circle(cx, cy, 1.5 * mm, fill=0, stroke=1)
                c.drawCentredString(cx, cy - 0.9 * mm, str(r))

        # 4. Khung hướng dẫn tô chì 2B (y = 82 đến 91 mm)
        c.rect(12 * mm, yt(82 + 9), 186 * mm, 9 * mm, fill=0, stroke=1)
        c.setFont(bold_font, 7.5)
        c.drawString(14 * mm, yt(85.5), "HƯỚNG DẪN TÔ ĐÁP ÁN: Dùng bút chì 2B tô kín vòng tròn đáp án được chọn. Tẩy sạch khi muốn đổi đáp án.")
        c.setFont(font_name, 7)
        c.drawString(14 * mm, yt(89.0), "Ví dụ:   [  ĐÚNG: ( ● )  ]     |     [  SAI: ( X )    ( / )    ( V )    ( - )  ]")

        # 5. Lưới 50 câu trắc nghiệm (y = 93 đến 278 mm) chia làm 2 cột
        col_w = 90.0
        cols_config = [
            (12, 1, 25),
            (108, 26, 50)
        ]
        labels = ["A", "B", "C", "D"]

        for col_x, start_q, end_q in cols_config:
            c.rect(col_x * mm, yt(93 + 185), col_w * mm, 185 * mm, fill=0, stroke=1)

            # Header cột
            c.setFillColor(rl_colors.HexColor("#e2e8f0"))
            c.rect(col_x * mm, yt(93 + 6), col_w * mm, 6 * mm, fill=1, stroke=1)
            c.setFillColor(rl_colors.black)

            c.setFont(bold_font, 8)
            c.drawCentredString((col_x + 10) * mm, yt(97), "CÂU")
            c.drawCentredString((col_x + 27) * mm, yt(97), "A")
            c.drawCentredString((col_x + 45) * mm, yt(97), "B")
            c.drawCentredString((col_x + 63) * mm, yt(97), "C")
            c.drawCentredString((col_x + 81) * mm, yt(97), "D")

            # 25 dòng câu hỏi
            row_h = 7.1
            for q_idx in range(start_q, end_q + 1):
                i = q_idx - start_q
                row_y = 99.0 + i * row_h

                if (i // 5) % 2 == 1:
                    c.setFillColor(rl_colors.HexColor("#f8fafc"))
                    c.rect(col_x * mm, yt(row_y + row_h), col_w * mm, row_h * mm, fill=1, stroke=0)
                    c.setFillColor(rl_colors.black)

                c.setStrokeColor(rl_colors.HexColor("#cbd5e1"))
                c.line(col_x * mm, yt(row_y + row_h), (col_x + col_w) * mm, yt(row_y + row_h))
                c.setStrokeColor(rl_colors.HexColor("#334155"))

                c.setFont(bold_font, 8)
                c.drawCentredString((col_x + 10) * mm, yt(row_y + 4.8), f"{q_idx:02d}.")

                bubble_x = [col_x + 27, col_x + 45, col_x + 63, col_x + 81]
                c.setFont(font_name, 7)
                for opt_idx in range(4):
                    bx = bubble_x[opt_idx] * mm
                    by = yt(row_y + 3.5)
                    c.circle(bx, by, 2.4 * mm, fill=0, stroke=1)
                    c.drawCentredString(bx, by - 0.9 * mm, labels[opt_idx])

        # 6. Chân trang OMR
        c.setFont(italic_font, 7)
        c.drawCentredString(
            105 * mm,
            yt(283),
            f"Mã nhận dạng OMR: *OMR-50-VN-{exam_code}* | Thí sinh giữ phiếu phẳng, không làm rách hoặc vấy bẩn vào các ô quang học."
        )
