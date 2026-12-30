# -*- coding: utf-8 -*-
"""ReportLab dynamic multi-part OMR bubble sheet canvas and PDF builder."""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional, Tuple

from .blueprint_helpers import (
    compute_section_aware_numbers,
    get_question_type,
    partition_exam_questions,
    resolve_answer_mode,
)
from .pdf_rl_common import REPORTLAB_AVAILABLE, RL_A4, RL_MM, rl_canvas, rl_colors


class _ReportLabOMRDynMixin:
    @classmethod
    def draw_dynamic_omr_canvas(
        cls,
        c: rl_canvas.Canvas,
        font_name: str,
        questions: List[Dict[str, Any]],
        university: str = "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM",
        faculty: str = "Khoa Công nghệ Thông tin",
        subject: str = "Môn học",
        exam_code: str = "101",
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        exam_lang: str = "vi",
    ):
        """Vẽ Phiếu trả lời OMR đa phần chuẩn Bộ GD&ĐT 2025 (TN ABCD, Đúng/Sai a-d Đ/S, Trả lời ngắn 4 cột, Ghép đôi, Tự luận)."""
        mm = RL_MM
        bold_font = f"{font_name}-Bold" if font_name != "Helvetica" else "Helvetica-Bold"
        italic_font = f"{font_name}-Italic" if font_name != "Helvetica" else "Helvetica-Oblique"

        def yt(y_mm: float) -> float:
            return (297.0 - y_mm) * mm

        # Vẽ phần đầu (4 góc quang học, thông tin thí sinh, SBD, Mã đề) giống chuẩn OMR 50 câu
        c.setFillColor(rl_colors.black)
        c.rect(8 * mm, yt(8 + 3.5), 8 * mm, 3.5 * mm, fill=1, stroke=0)
        c.rect(194 * mm, yt(8 + 3.5), 8 * mm, 3.5 * mm, fill=1, stroke=0)
        c.rect(8 * mm, yt(285 + 3.5), 8 * mm, 3.5 * mm, fill=1, stroke=0)
        c.rect(194 * mm, yt(285 + 3.5), 8 * mm, 3.5 * mm, fill=1, stroke=0)

        c.setFont(bold_font, 10)
        c.drawString(12 * mm, yt(14), university.upper())
        c.setFont(font_name, 8)
        c.drawRightString(198 * mm, yt(14), "HỘI ĐỒNG KHẢO THÍ & BẢO ĐẢM CHẤT LƯỢNG")
        c.setFont(bold_font, 13)
        c.drawCentredString(105 * mm, yt(21), "PHIẾU TRẢ LỜI TRẮC NGHIỆM (CHUẨN BỘ GD&ĐT 2025)")
        c.setFont(italic_font, 8)
        c.drawCentredString(105 * mm, yt(25), f"TỰ ĐỘNG THEO CẤU TRÚC ĐỀ THI ({len(questions)} CÂU) — MÃ ĐỀ {exam_code}")

        c.setStrokeColor(rl_colors.HexColor("#334155"))
        c.setLineWidth(0.8)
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
        max_val_w = 76 * mm
        for lbl, val in fields:
            c.setFont(bold_font, 7.8)
            c.drawString(14 * mm, yt(curr_y), lbl)
            c.setFont(font_name, 7.8)
            render_val = str(val)
            if c.stringWidth(render_val, font_name, 7.8) > max_val_w:
                while render_val and c.stringWidth(render_val + "...", font_name, 7.8) > max_val_w:
                    render_val = render_val[:-1].rstrip()
                render_val += "..."
            c.drawString(45 * mm, yt(curr_y), render_val)
            curr_y += 6.0

        # SBD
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

        # Mã đề
        c.rect(173 * mm, yt(29 + 51), 25 * mm, 51 * mm, fill=0, stroke=1)
        c.setFont(bold_font, 8)
        c.drawCentredString(185.5 * mm, yt(33.5), "MÃ ĐỀ")
        code_col_w = 25.0 / 3.0
        clean_code = str(exam_code or "").strip()
        code_str = clean_code.zfill(3)[-3:] if clean_code else ""
        for col in range(3):
            c.rect((173 + col * code_col_w) * mm, yt(34 + 5.5), code_col_w * mm, 5.5 * mm, fill=0, stroke=1)
            if code_str:
                c.setFont(bold_font, 8)
                c.drawCentredString((173 + col * code_col_w + code_col_w / 2.0) * mm, yt(38), code_str[col])
        c.setFont(font_name, 6.5)
        for r in range(10):
            row_y = 42.0 + r * 3.7
            for col in range(3):
                cx = (173 + col * code_col_w + code_col_w / 2.0) * mm
                cy = yt(row_y)
                if code_str and str(r) == code_str[col]:
                    c.setFillColor(rl_colors.HexColor("#cbd5e1"))
                    c.circle(cx, cy, 1.5 * mm, fill=1, stroke=1)
                    c.setFillColor(rl_colors.black)
                else:
                    c.circle(cx, cy, 1.5 * mm, fill=0, stroke=1)
                c.drawCentredString(cx, cy - 0.9 * mm, str(r))

        c.rect(12 * mm, yt(82 + 8), 186 * mm, 8 * mm, fill=0, stroke=1)
        c.setFont(bold_font, 7.2)
        c.drawString(14 * mm, yt(86.5), "HƯỚNG DẪN: Dùng bút chì 2B tô kín (●) câu Trắc nghiệm & Đúng/Sai (Đ/S); ghi đáp án Trả lời ngắn vào ô quy chuẩn.")

        # Nhóm câu hỏi theo từng dạng để vẽ OMR chuẩn
        y_cursor = 94.0

        def ensure_space(needed_mm: float):
            nonlocal y_cursor
            if y_cursor + needed_mm > 280.0:
                c.showPage()
                y_cursor = 18.0

        has_mixed = any(resolve_answer_mode(q, exam_standard) != "WRITTEN" for q in questions) and any(
            resolve_answer_mode(q, exam_standard) == "WRITTEN" for q in questions
        )
        section_nums = compute_section_aware_numbers(
            questions,
            exam_standard=exam_standard,
            has_mixed_parts=has_mixed,
            exam_lang=exam_lang,
            part_numbering_mode=part_numbering_mode,
        )
        mcq_items = []
        tf_items = []
        sa_items = []
        match_items: List[Tuple[int, Dict[str, Any]]] = []
        written_items = []
        for i, q in enumerate(questions):
            disp_n = section_nums[i] if i < len(section_nums) else (i + 1)
            q_mode = resolve_answer_mode(q, exam_standard)
            q_type = get_question_type(q)
            if q_mode == "WRITTEN":
                written_items.append((disp_n, q))
            elif q_mode != "MCQ_OMR" and (q_type == "TRUE_FALSE_GROUP" or (q.get("statements") and q_mode != "MCQ_OMR")):
                tf_items.append((disp_n, q))
            elif q_mode == "OMR_2025" and q_type == "SHORT_ANSWER":
                sa_items.append((disp_n, q))
            elif q_mode == "MCQ_OMR":
                mcq_items.append((disp_n, q))

        if mcq_items:
            ensure_space(16)
            c.setFillColor(rl_colors.HexColor("#e2e8f0"))
            c.rect(12 * mm, yt(y_cursor + 6), 186 * mm, 6 * mm, fill=1, stroke=1)
            c.setFillColor(rl_colors.black)
            c.setFont(bold_font, 8)
            c.drawString(14 * mm, yt(y_cursor + 4.2), "PHẦN TRẮC NGHIỆM LỰA CHỌN (TÔ A / B / C / D)")
            y_cursor += 7.5
            import math as _math
            cols_n, row_step = 3, 7.0
            offset = 0
            while offset < len(mcq_items):
                avail_rows = max(1, int((280.0 - y_cursor) // row_step))
                block = mcq_items[offset:offset + avail_rows * cols_n]
                b_rows = _math.ceil(len(block) / cols_n)
                for r_i in range(b_rows):
                    for col_i in range(cols_n):
                        idx_b = col_i * b_rows + r_i
                        if idx_b >= len(block):
                            continue
                        q_num, q_obj = block[idx_b]
                        bx_base = 14 + col_i * 62
                        c.setFont(bold_font, 7.8)
                        c.drawString(bx_base * mm, yt(y_cursor + 4.5), f"Câu {q_num:02d}:")
                        for o_i, lbl in enumerate(["A", "B", "C", "D"]):
                            cx = (bx_base + 18 + o_i * 9.5) * mm
                            cy = yt(y_cursor + 3.5)
                            c.circle(cx, cy, 2.2 * mm, fill=0, stroke=1)
                            c.setFont(font_name, 6.8)
                            c.drawCentredString(cx, cy - 0.8 * mm, lbl)
                    y_cursor += row_step
                offset += len(block)
                if offset < len(mcq_items):
                    ensure_space(999.0)
            y_cursor += 3.0

        if tf_items:
            ensure_space(22)
            c.setFillColor(rl_colors.HexColor("#d1fae5"))
            c.rect(12 * mm, yt(y_cursor + 6), 186 * mm, 6 * mm, fill=1, stroke=1)
            c.setFillColor(rl_colors.black)
            c.setFont(bold_font, 8)
            c.drawString(14 * mm, yt(y_cursor + 4.2), "PHẦN ĐÚNG / SAI 4 Ý (MỖI Ý a, b, c, d TÔ ĐÚNG [Đ] HOẶC SAI [S])")
            y_cursor += 7.5
            for q_num, q_obj in tf_items:
                ensure_space(10)
                c.rect(12 * mm, yt(y_cursor + 8), 186 * mm, 8 * mm, fill=0, stroke=1)
                c.setFont(bold_font, 8)
                c.drawString(14 * mm, yt(y_cursor + 5), f"Câu {q_num:02d}:")
                stmts = q_obj.get("statements") or [{"label": "a"}, {"label": "b"}, {"label": "c"}, {"label": "d"}]
                for s_i, st in enumerate(stmts[:4]):
                    sx = 34 + s_i * 41
                    lbl_s = st.get("label") or chr(97 + s_i)
                    c.setFont(bold_font, 7.5)
                    c.drawString(sx * mm, yt(y_cursor + 5), f"{lbl_s})")
                    for b_i, b_lbl in enumerate(["Đ", "S"]):
                        cx = (sx + 10 + b_i * 9) * mm
                        cy = yt(y_cursor + 4)
                        c.circle(cx, cy, 2.3 * mm, fill=0, stroke=1)
                        c.setFont(font_name, 7)
                        c.drawCentredString(cx, cy - 0.9 * mm, b_lbl)
                y_cursor += 9.0
            y_cursor += 3.0

        if sa_items:
            ensure_space(24)
            c.setFillColor(rl_colors.HexColor("#fef3c7"))
            c.rect(12 * mm, yt(y_cursor + 6), 186 * mm, 6 * mm, fill=1, stroke=1)
            c.setFillColor(rl_colors.black)
            c.setFont(bold_font, 8)
            c.drawString(14 * mm, yt(y_cursor + 4.2), "PHẦN TRẢ LỜI NGẮN / ĐIỀN SỐ (4–6 KÝ TỰ: -, ,, 0–9 HOẶC TỪ KHÓA)")
            y_cursor += 7.5
            for row_start in range(0, len(sa_items), 3):
                ensure_space(12)
                row_slice = sa_items[row_start:row_start + 3]
                for col_i, (q_num, q_obj) in enumerate(row_slice):
                    bx = 14 + col_i * 62
                    c.setFont(bold_font, 8)
                    c.drawString(bx * mm, yt(y_cursor + 5.5), f"Câu {q_num:02d}:")
                    ans_txt = str(q_obj.get("shortAnswer") or q_obj.get("short_answer") or "").strip()
                    slot_count = min(6, max(4, len(ans_txt)))
                    box_w = 6.8 if slot_count > 4 else 8.5
                    step_x = 7.3 if slot_count > 4 else 9.5
                    for slot in range(slot_count):
                        c.rect((bx + 14.5 + slot * step_x) * mm, yt(y_cursor + 8), box_w * mm, 7 * mm, fill=0, stroke=1)
                y_cursor += 10.5
            y_cursor += 3.0

        if match_items:
            ensure_space(18)
            c.setFillColor(rl_colors.HexColor("#cffafe"))
            c.rect(12 * mm, yt(y_cursor + 6), 186 * mm, 6 * mm, fill=1, stroke=1)
            c.setFillColor(rl_colors.black)
            c.setFont(bold_font, 8)
            c.drawString(14 * mm, yt(y_cursor + 4.2), "PHẦN GHÉP ĐÔI CỘT A – CỘT B (TÔ ĐÁP ÁN TƯƠNG ỨNG TỪNG Ý 1..4)")
            y_cursor += 7.5
            for q_num, q_obj in match_items:
                ensure_space(10)
                c.rect(12 * mm, yt(y_cursor + 8), 186 * mm, 8 * mm, fill=0, stroke=1)
                c.setFont(bold_font, 8)
                c.drawString(14 * mm, yt(y_cursor + 5), f"Câu {q_num:02d}:")
                p_len = min(len(q_obj.get("matchingPairs") or []) or 4, 4)
                for p_i in range(p_len):
                    px = 34 + p_i * 41
                    c.setFont(bold_font, 7.2)
                    c.drawString(px * mm, yt(y_cursor + 5), f"{p_i + 1}-")
                    for o_i, lbl in enumerate(["A", "B", "C", "D"]):
                        cx = (px + 8 + o_i * 6.8) * mm
                        cy = yt(y_cursor + 4)
                        c.circle(cx, cy, 1.8 * mm, fill=0, stroke=1)
                        c.setFont(font_name, 6)
                        c.drawCentredString(cx, cy - 0.7 * mm, lbl)
                y_cursor += 9.0
            y_cursor += 3.0

        if written_items:
            ensure_space(14)
            c.setFillColor(rl_colors.HexColor("#fef3c7"))
            c.rect(12 * mm, yt(y_cursor + 6), 186 * mm, 6 * mm, fill=1, stroke=1)
            c.setFillColor(rl_colors.black)
            c.setFont(bold_font, 7.6)
            omr_cnt = len(mcq_items) + len(tf_items) + len(sa_items)
            c.drawString(14 * mm, yt(y_cursor + 4.2), f"LƯU Ý ĐỀ THI KẾT HỢP: Phần II Tự luận / Làm giấy ({len(written_items)} câu) làm trực tiếp trên đề/giấy thi — KHÔNG tô OMR.")
            y_cursor += 9.0

        c.setFont(italic_font, 7)
        c.drawCentredString(
            105 * mm,
            yt(283),
            f"Mã nhận dạng OMR: *OMR-MULTI-2025-{exam_code}* | Phiếu động sinh chuẩn theo cấu trúc bài thi."
        )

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
        """Sinh riêng tệp PDF Phiếu OMR động từ nguồn sự thật duy nhất `omr_sheet_builder`."""
        font_name = cls.setup_fonts()
        try:
            from .omr_sheet_builder import build_omr_pdf_bytes
        except ImportError:
            from exporters.omr_sheet_builder import build_omr_pdf_bytes
        return build_omr_pdf_bytes(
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
