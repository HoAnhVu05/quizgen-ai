# -*- coding: utf-8 -*-
"""Word exporter OMR 50 sheet and A4 institutional header builder."""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches, Pt, RGBColor

from .blueprint_helpers import detect_exam_language


class _WordOMRHeaderMixin:
    @classmethod
    def draw_omr_50_sheet(
        cls,
        doc: Document,
        university: str = "ĐẠI HỌC QUỐC GIA",
        faculty: str = "Khoa Công nghệ Thông tin",
        subject: str = "Môn học",
        exam_code: str = "101",
        is_new_page: bool = True
    ):
        """
        Vẽ Phiếu trả lời trắc nghiệm chuẩn 50 câu thi đại học vào tài liệu Word (.docx):
        - Header 2 cột: Tên trường/khoa và Hội đồng khảo thí & Mã đề
        - Tiêu đề nổi bật: PHIẾU TRẢ LỜI TRẮC NGHIỆM CHUẨN 50 CÂU
        - Khung thông tin cá nhân thí sinh (Ghi bằng bút mực)
        - Khung Số Báo Danh (SBD 6 chữ số) và Mã Đề thi (3 chữ số)
        - Hướng dẫn tô đáp án bằng bút chì 2B
        - Lưới 50 câu trắc nghiệm chia 2 cột lớn (Câu 01-25 và Câu 26-50), mỗi câu 4 ô tô [ A ] [ B ] [ C ] [ D ]
        - Chân trang định danh OMR quang học
        """
        if is_new_page:
            doc.add_page_break()

        # 1. Header bảng 2 cột
        header_table = doc.add_table(rows=1, cols=2)
        header_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        c_left, c_right = header_table.rows[0].cells
        
        p_left = c_left.paragraphs[0]
        p_left.paragraph_format.space_before = Pt(0)
        p_left.paragraph_format.space_after = Pt(2)
        r_u = p_left.add_run(f"{university.upper()}\n")
        r_u.bold = True
        r_u.font.size = Pt(9.5)
        r_f = p_left.add_run(f"{faculty.upper()}")
        r_f.font.size = Pt(8.5)

        p_right = c_right.paragraphs[0]
        p_right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_right.paragraph_format.space_before = Pt(0)
        p_right.paragraph_format.space_after = Pt(2)
        r_hd = p_right.add_run("HỘI ĐỒNG KHẢO THÍ & BẢO ĐẢM CHẤT LƯỢNG\n")
        r_hd.bold = True
        r_hd.font.size = Pt(9)
        r_md = p_right.add_run(f"MÃ ĐỀ THI: {exam_code}")
        r_md.bold = True
        r_md.font.size = Pt(9.5)

        # 2. Tiêu đề Phiếu trả lời trắc nghiệm
        p_title = doc.add_paragraph()
        p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_title.paragraph_format.space_before = Pt(4)
        p_title.paragraph_format.space_after = Pt(1)
        r_title = p_title.add_run("PHIẾU TRẢ LỜI TRẮC NGHIỆM")
        r_title.bold = True
        r_title.font.size = Pt(13)

        p_sub = doc.add_paragraph()
        p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_sub.paragraph_format.space_before = Pt(0)
        p_sub.paragraph_format.space_after = Pt(4)
        r_sub = p_sub.add_run("CHUẨN 50 CÂU THI ĐẠI HỌC VÀ KHẢO THÍ CHUẨN HÓA")
        r_sub.italic = True
        r_sub.font.size = Pt(8)

        # 3. Khung Thông tin Thí sinh & Số Báo Danh / Mã đề
        info_table = doc.add_table(rows=1, cols=2)
        info_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        c_info, c_sbd = info_table.rows[0].cells
        c_info.width = Inches(4.3)
        c_sbd.width = Inches(2.7)

        # Khung thông tin cá nhân
        p_info = c_info.paragraphs[0]
        p_info.paragraph_format.space_before = Pt(0)
        p_info.paragraph_format.space_after = Pt(2)
        r_ih = p_info.add_run("THÔNG TIN THÍ SINH (Ghi bằng bút mực):\n")
        r_ih.bold = True
        r_ih.font.size = Pt(8.5)

        fields = [
            "• Họ và tên: ..........................................................................",
            "• Ngày sinh: ....../....../........   Giới tính: Nam [   ]  Nữ [   ]",
            "• Lớp / Phòng thi: ...........................   Số bàn: .............",
            f"• Môn thi: {subject} ({faculty})",
            "• Chữ ký GT 1: .....................  Chữ ký GT 2: ....................."
        ]
        for f in fields:
            p = c_info.add_paragraph()
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            r = p.add_run(f)
            r.font.size = Pt(8)

        # Khung SBD & Mã đề
        p_sbd = c_sbd.paragraphs[0]
        p_sbd.paragraph_format.space_before = Pt(0)
        p_sbd.paragraph_format.space_after = Pt(2)
        r_sh = p_sbd.add_run("SỐ BÁO DANH & MÃ ĐỀ:\n")
        r_sh.bold = True
        r_sh.font.size = Pt(8.5)

        p_sbd_box = c_sbd.add_paragraph()
        p_sbd_box.paragraph_format.space_before = Pt(1)
        p_sbd_box.paragraph_format.space_after = Pt(1)
        code_str = str(exam_code).zfill(3)[-3:]
        r_sb = p_sbd_box.add_run(f"SBD: [  ] [  ] [  ] [  ] [  ] [  ]  |  MÃ ĐỀ: [ {code_str[0]} ] [ {code_str[1]} ] [ {code_str[2]} ]\n")
        r_sb.font.size = Pt(8)
        r_sb.bold = True

        p_sbd_grid = c_sbd.add_paragraph()
        p_sbd_grid.paragraph_format.space_before = Pt(1)
        p_sbd_grid.paragraph_format.space_after = Pt(1)
        p_sbd_grid.add_run("Tô số: (0) (1) (2) (3) (4) (5) (6) (7) (8) (9)").font.size = Pt(7.5)

        # 4. Hướng dẫn tô chì 2B
        p_guide = doc.add_paragraph()
        p_guide.paragraph_format.space_before = Pt(3)
        p_guide.paragraph_format.space_after = Pt(3)
        r_gh = p_guide.add_run("HƯỚNG DẪN TÔ ĐÁP ÁN: ")
        r_gh.bold = True
        r_gh.font.size = Pt(7.5)
        r_gt = p_guide.add_run("Dùng bút chì 2B tô kín vòng tròn phương án chọn. [ ĐÚNG: ( ● ) ]   [ SAI: ( X )  ( / )  ( - ) ]")
        r_gt.font.size = Pt(7.5)

        # 5. Lưới 50 câu trắc nghiệm (chia 2 cột lớn: Câu 01-25 & Câu 26-50)
        grid = doc.add_table(rows=26, cols=10)
        grid.style = 'Table Grid'
        grid.alignment = WD_TABLE_ALIGNMENT.CENTER

        hdr = grid.rows[0].cells
        cls._set_cell_background(hdr[0], "E2E8F0")
        hdr[0].text = "CÂU"
        for j in range(1, 5):
            cls._set_cell_background(hdr[j], "E2E8F0")
            hdr[j].text = ["A", "B", "C", "D"][j-1]

        cls._set_cell_background(hdr[5], "E2E8F0")
        hdr[5].text = "CÂU"
        for j in range(6, 10):
            cls._set_cell_background(hdr[j], "E2E8F0")
            hdr[j].text = ["A", "B", "C", "D"][j-6]

        for j in range(10):
            p_h = hdr[j].paragraphs[0]
            p_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_h.paragraph_format.space_before = Pt(1)
            p_h.paragraph_format.space_after = Pt(1)
            if p_h.runs:
                p_h.runs[0].font.size = Pt(7.5)
                p_h.runs[0].bold = True

        labels = ["A", "B", "C", "D"]
        for i in range(25):
            row = grid.rows[i + 1].cells
            q_left = i + 1
            q_right = i + 26

            # Cột trái
            row[0].text = f"{q_left:02d}"
            p_l = row[0].paragraphs[0]
            p_l.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_l.paragraph_format.space_before = Pt(0.5)
            p_l.paragraph_format.space_after = Pt(0.5)
            if p_l.runs:
                p_l.runs[0].font.size = Pt(7.5)
                p_l.runs[0].bold = True

            for opt in range(4):
                row[opt + 1].text = f"[ {labels[opt]} ]"
                p_opt = row[opt + 1].paragraphs[0]
                p_opt.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_opt.paragraph_format.space_before = Pt(0.5)
                p_opt.paragraph_format.space_after = Pt(0.5)
                if p_opt.runs:
                    p_opt.runs[0].font.size = Pt(7)

            # Cột phải
            row[5].text = f"{q_right:02d}"
            p_r = row[5].paragraphs[0]
            p_r.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_r.paragraph_format.space_before = Pt(0.5)
            p_r.paragraph_format.space_after = Pt(0.5)
            if p_r.runs:
                p_r.runs[0].font.size = Pt(7.5)
                p_r.runs[0].bold = True

            for opt in range(4):
                row[opt + 6].text = f"[ {labels[opt]} ]"
                p_opt = row[opt + 6].paragraphs[0]
                p_opt.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_opt.paragraph_format.space_before = Pt(0.5)
                p_opt.paragraph_format.space_after = Pt(0.5)
                if p_opt.runs:
                    p_opt.runs[0].font.size = Pt(7)

        # 6. Chân phiếu OMR
        p_ft = doc.add_paragraph()
        p_ft.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_ft.paragraph_format.space_before = Pt(3)
        p_ft.paragraph_format.space_after = Pt(0)
        r_ft = p_ft.add_run(f"Mã nhận dạng OMR: *OMR-50-VN-{exam_code}* | Thí sinh giữ phiếu phẳng, không làm rách hoặc vấy bẩn.")
        r_ft.italic = True
        r_ft.font.size = Pt(7)

    @classmethod
    def _add_exam_header_table(
        cls,
        doc: Document,
        *,
        university: str,
        faculty: str,
        exam_title: str,
        subject: str,
        exam_code: str,
        duration_minutes: int,
        has_mixed_parts: bool,
        is_en: bool,
        custom_stu_name: str,
        custom_stu_id: str,
        custom_code_lbl: str,
    ) -> None:
        """Render khung Header 2 hàng chuẩn A4 (tái sử dụng cho cả Tờ 1 và Tờ 2 khi tách phần)."""
        hdr_tbl = doc.add_table(rows=2, cols=3)
        hdr_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        hdr_tbl.autofit = False
        cls._set_table_outer_box(hdr_tbl, border_hex="1E293B", sz="12", inner_h_hex="CBD5E1")
        grid_widths_in = [3.45, 1.45, 2.00]
        try:
            tbl_pr = hdr_tbl._tbl.tblPr
            for old_w in tbl_pr.findall('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tblW'):
                tbl_pr.remove(old_w)
            tbl_pr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="9936" w:type="dxa"/>'))
            tbl_grid = hdr_tbl._tbl.tblGrid
            for old_gc in list(tbl_grid):
                tbl_grid.remove(old_gc)
            for w_in in grid_widths_in:
                tbl_grid.append(parse_xml(f'<w:gridCol {nsdecls("w")} w:w="{int(w_in * 1440)}"/>'))
        except Exception:
            pass

        c_tl = hdr_tbl.rows[0].cells[0]
        c_tr = hdr_tbl.rows[0].cells[1].merge(hdr_tbl.rows[0].cells[2])
        c_bl = hdr_tbl.rows[1].cells[0].merge(hdr_tbl.rows[1].cells[1])
        c_br = hdr_tbl.rows[1].cells[2]
        c_tl.width = Inches(3.45)
        c_tr.width = Inches(3.45)
        c_bl.width = Inches(4.90)
        c_br.width = Inches(2.00)
        for c in (c_tl, c_tr, c_bl, c_br):
            cls._set_cell_margins(c, top=90, bottom=90, left=120, right=120)

        p_tl = c_tl.paragraphs[0]
        p_tl.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_tl.paragraph_format.space_before = Pt(0)
        p_tl.paragraph_format.space_after = Pt(2)
        r_u = p_tl.add_run(f"{university.upper()}\n")
        r_u.bold = True
        r_u.font.size = Pt(9.5)
        r_u.font.color.rgb = RGBColor(51, 65, 85)
        r_f = p_tl.add_run(f"{faculty.upper()}")
        r_f.bold = True
        r_f.font.size = Pt(10)

        p_tr = c_tr.paragraphs[0]
        p_tr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_tr.paragraph_format.space_before = Pt(0)
        p_tr.paragraph_format.space_after = Pt(2)
        default_hdr_title = (
            ("STANDARDIZED MULTI-PART EXAM" if has_mixed_parts else "EXAMINATION PAPER")
            if is_en
            else ("ĐỀ THI ĐA PHẦN CHUẨN HÓA" if has_mixed_parts else "ĐỀ THI KẾT THÚC HỌC PHẦN")
        )
        r_et = p_tr.add_run(f"{(exam_title or default_hdr_title).upper()}\n")
        r_et.bold = True
        r_et.font.size = Pt(10.5)
        subj_lbl = "Subject:" if is_en else "Học phần:"
        r_sub_l = p_tr.add_run(f"{subj_lbl} {subject}\n")
        r_sub_l.bold = True
        r_sub_l.font.size = Pt(9.5)
        dur_txt = (
            f"Time allowed: {duration_minutes} minutes (No reference materials)"
            if is_en
            else f"Thời gian làm bài: {duration_minutes} phút (Không kể thời gian phát đề)"
        )
        r_dur = p_tr.add_run(dur_txt)
        r_dur.font.size = Pt(9)
        r_dur.font.color.rgb = RGBColor(71, 85, 105)

        p_bl = c_bl.paragraphs[0]
        p_bl.paragraph_format.space_before = Pt(2)
        p_bl.paragraph_format.space_after = Pt(0)
        s_name = custom_stu_name or ("Student Name:" if is_en else "Họ và tên sinh viên:")
        s_id = custom_stu_id or ("ID:" if is_en else "MSSV:")
        r_stu = p_bl.add_run(
            f"{s_name} ........................................................   {s_id} ........................"
        )
        r_stu.font.size = Pt(9.5)

        p_br = c_br.paragraphs[0]
        p_br.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_br.paragraph_format.space_before = Pt(2)
        p_br.paragraph_format.space_after = Pt(0)
        cls._set_cell_background(c_br, "F8FAFC")
        code_pfx = custom_code_lbl or ("TEST CODE:" if is_en else "MÃ ĐỀ:")
        r_code = p_br.add_run(f"{code_pfx.rstrip()} {exam_code}")
        r_code.bold = True
        r_code.font.size = Pt(10.5)
