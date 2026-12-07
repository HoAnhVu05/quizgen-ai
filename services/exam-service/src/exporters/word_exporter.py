import io
import os
import re
import base64
import urllib.request
from typing import List, Dict, Any, Optional, Tuple
from PIL import Image as PILImage
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from .blueprint_helpers import (
    get_question_type,
    resolve_section_title,
    extract_matching_display,
    resolve_answer_key_and_explanation,
    has_multipart_omr_types,
    has_machine_scorable_omr,
    repair_latex_control_chars,
    resolve_image_layout,
    resolve_image_offset,
    clean_latex_to_text,
    resolve_answer_mode,
    partition_exam_questions,
    get_part_aware_question_number,
    detect_exam_language,
    normalize_section_header,
    format_tf_option_text_for_lang,
)

class WordExamExporter:
    @classmethod
    def _resolve_image_stream(cls, img_source: Any) -> Optional[Tuple[io.BytesIO, float, float]]:
        """
        Nhận diện và nạp dữ liệu ảnh từ URL, Base64 data URI hoặc file path cục bộ.
        Trả về (BytesIO stream, original_width_px, original_height_px) hoặc None nếu lỗi.
        """
        if not img_source:
            return None

        raw_bytes: Optional[bytes] = None

        try:
            # 1. Nếu là bytes hoặc BytesIO
            if isinstance(img_source, (bytes, bytearray)):
                raw_bytes = bytes(img_source)
            elif isinstance(img_source, io.BytesIO):
                raw_bytes = img_source.getvalue()
            elif isinstance(img_source, str):
                img_source = img_source.strip()
                if not img_source:
                    return None

                # 2. Base64 Data URI (ví dụ: data:image/png;base64,...)
                if img_source.startswith("data:image/") and ";base64," in img_source:
                    b64_part = img_source.split(";base64,")[1]
                    raw_bytes = base64.b64decode(b64_part)
                # 3. Chuỗi Base64 dài thuần
                elif len(img_source) > 200 and not img_source.startswith("http") and not os.path.exists(img_source):
                    try:
                        raw_bytes = base64.b64decode(img_source)
                    except Exception:
                        pass

                # 4. Web URL (http/https hoặc /api/ nội bộ)
                if not raw_bytes:
                    target_url = img_source
                    if img_source.startswith("/"):
                        gw_base = os.getenv("API_GATEWAY_URL", "http://api-gateway:8000" if os.path.exists("/.dockerenv") else "http://127.0.0.1:8000").rstrip("/")
                        target_url = f"{gw_base}{img_source}"
                    if target_url.startswith("http://") or target_url.startswith("https://"):
                        try:
                            req = urllib.request.Request(
                                target_url,
                                headers={"User-Agent": "QuizGenAI-WordExporter/1.0"}
                            )
                            with urllib.request.urlopen(req, timeout=4) as resp:
                                raw_bytes = resp.read()
                        except Exception:
                            pass

                # 5. File path cục bộ và media nội bộ của document-service
                if not raw_bytes:
                    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
                    clean_fname = os.path.basename(img_source.split("?")[0])
                    doc_data = os.path.join(repo_root, "services", "document-service", "data")
                    candidates = [
                        img_source,
                        os.path.abspath(img_source),
                        os.path.join(doc_data, "extracted_images", clean_fname),
                        os.path.join(doc_data, "question_attachments", clean_fname),
                        os.path.join(doc_data, "forum_attachments", clean_fname),
                        os.path.join(doc_data, "uploads", clean_fname),
                        os.path.join(repo_root, img_source.lstrip("/\\")),
                        os.path.join(repo_root, "services", "document-service", img_source.lstrip("/\\")),
                        os.path.join(repo_root, "services", "document-service", "data", img_source.lstrip("/\\")),
                        os.path.join(repo_root, "services", "document-service", "uploads", img_source.lstrip("/\\")),
                        os.path.join(repo_root, "uploads", img_source.lstrip("/\\")),
                        os.path.join(os.getcwd(), img_source.lstrip("/\\")),
                    ]
                    # Thử thêm các đuôi mở rộng phổ biến
                    stem = os.path.splitext(clean_fname)[0]
                    for ext in [".png", ".jpg", ".jpeg", ".webp"]:
                        candidates.append(os.path.join(doc_data, "extracted_images", f"{stem}{ext}"))
                        candidates.append(os.path.join(doc_data, "question_attachments", f"{stem}{ext}"))
                    for p in candidates:
                        if os.path.isfile(p):
                            try:
                                with open(p, "rb") as f:
                                    raw_bytes = f.read()
                                break
                            except Exception:
                                continue

            if not raw_bytes:
                return None

            # Xử lý nếu dữ liệu là SVG hoặc cần vẽ khung đồ họa thay thế
            if raw_bytes.strip().startswith(b"<svg") or raw_bytes.strip().startswith(b"<?xml"):
                try:
                    from PIL import ImageDraw
                    fallback_img = PILImage.new('RGB', (560, 160), color='#F8FAFC')
                    draw = ImageDraw.Draw(fallback_img)
                    draw.rectangle([(2, 2), (557, 157)], outline='#CBD5E1', width=2)
                    draw.rectangle([(250, 20), (310, 70)], outline='#94A3B8', fill='#F1F5F9', width=1)
                    draw.text((280, 95), f"So do hoc thuat: {clean_fname[:40]}", fill='#1E293B', anchor='mm')
                    draw.text((280, 125), "(Hinh anh dinh kem theo de thi)", fill='#64748B', anchor='mm')
                    buf = io.BytesIO()
                    fallback_img.save(buf, format="PNG")
                    buf.seek(0)
                    return buf, 560.0, 160.0
                except Exception:
                    return None

            # Kiểm tra và lấy kích thước gốc bằng Pillow
            try:
                pil_img = PILImage.open(io.BytesIO(raw_bytes))
            except Exception:
                from PIL import ImageDraw
                fallback_img = PILImage.new('RGB', (560, 160), color='#F8FAFC')
                draw = ImageDraw.Draw(fallback_img)
                draw.rectangle([(2, 2), (557, 157)], outline='#CBD5E1', width=2)
                draw.text((280, 80), f"So do dinh kem: {clean_fname[:40]}", fill='#1E293B', anchor='mm')
                buf = io.BytesIO()
                fallback_img.save(buf, format="PNG")
                buf.seek(0)
                return buf, 560.0, 160.0
            w_px, h_px = pil_img.size

            buf = io.BytesIO()
            if pil_img.format not in ("PNG", "JPEG", "JPG"):
                if pil_img.mode in ("RGBA", "LA", "P"):
                    pil_img.save(buf, format="PNG")
                else:
                    pil_img.convert("RGB").save(buf, format="JPEG", quality=95)
                buf.seek(0)
            else:
                buf = io.BytesIO(raw_bytes)

            return buf, float(w_px), float(h_px)
        except Exception:
            return None

    @classmethod
    def _insert_question_diagram(cls, doc: Document, q: Dict[str, Any]):
        """
        Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi,
        căn giữa và điều chỉnh kích thước chuẩn lề in A4.
        """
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
        if not img_ref:
            return

        res = cls._resolve_image_stream(img_ref)
        if not res:
            return

        stream, orig_w, orig_h = res
        width_pct, _align_str = resolve_image_layout(q)
        offset_pct = resolve_image_offset(q)

        # Chuẩn kích thước in A4 theo tỷ lệ người dùng chọn (vùng nội dung ~6.2 inch)
        MAX_W = 6.2 * (width_pct / 100.0)
        MAX_H = 3.8 if width_pct >= 80 else 3.0
        aspect = orig_h / max(orig_w, 1.0)

        calc_w = MAX_W
        calc_h = calc_w * aspect
        if calc_h > MAX_H:
            calc_h = MAX_H
            calc_w = calc_h / aspect

        left_indent_in = max(0.0, (6.2 - calc_w) * (offset_pct / 100.0))

        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_img.paragraph_format.left_indent = Inches(left_indent_in)
        p_img.paragraph_format.space_before = Pt(4)
        p_img.paragraph_format.space_after = Pt(2)
        r_img = p_img.add_run()
        r_img.add_picture(stream, width=Inches(calc_w), height=Inches(calc_h))

        caption = (
            q.get("imageCaption") or
            q.get("image_caption") or
            q.get("caption") or
            q.get("diagramCaption") or
            q.get("diagram_caption") or
            ""
        )
        if caption:
            p_cap = doc.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p_cap.paragraph_format.left_indent = Inches(left_indent_in)
            p_cap.paragraph_format.space_before = Pt(0)
            p_cap.paragraph_format.space_after = Pt(4)
            r_cap = p_cap.add_run(f"({caption})")
            r_cap.italic = True
            r_cap.font.size = Pt(8.5)
            r_cap.font.color.rgb = RGBColor(100, 116, 139)

    @classmethod
    def _set_cell_background(cls, cell, hex_color: str):
        """Đặt màu nền cho ô bảng trong Word."""
        try:
            tcPr = cell._tc.get_or_add_tcPr()
            shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
            tcPr.append(shd)
        except Exception:
            pass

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
    def generate_omr_50_docx(
        cls,
        university: str = "ĐẠI HỌC QUỐC GIA",
        faculty: str = "Khoa Công nghệ Thông tin",
        subject: str = "Môn học",
        exam_code: str = "101"
    ) -> bytes:
        """Sinh riêng tệp Word (.docx) 1 trang chỉ gồm duy nhất Phiếu trả lời trắc nghiệm OMR 50 câu."""
        doc = Document()
        for section in doc.sections:
            section.top_margin = Inches(0.5)
            section.bottom_margin = Inches(0.5)
            section.left_margin = Inches(0.6)
            section.right_margin = Inches(0.6)
        cls.draw_omr_50_sheet(
            doc=doc,
            university=university,
            faculty=faculty,
            subject=subject,
            exam_code=exam_code,
            is_new_page=False
        )
        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf.getvalue()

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
    ) -> bytes:
        doc = Document()
        exam_lang = detect_exam_language(questions, subject, exam_title, explicit_lang=exam_language)
        is_en = exam_lang == "en"

        # Căn lề khổ giấy A4 chuẩn khảo thí 2.0 cm (0.75 in)
        for section in doc.sections:
            section.top_margin = Inches(0.75)
            section.bottom_margin = Inches(0.75)
            section.left_margin = Inches(0.75)
            section.right_margin = Inches(0.75)

        # Header bảng 2 cột đối xứng
        header_table = doc.add_table(rows=1, cols=2)
        header_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell_left, cell_right = header_table.rows[0].cells
        
        # Cột trái: Thông tin Trường / Khoa
        p_left = cell_left.paragraphs[0]
        r1 = p_left.add_run(f"{university.upper()}\n")
        r1.bold = True
        r1.font.size = Pt(11)
        r2 = p_left.add_run(f"{faculty.upper()}\n-------------------")
        r2.font.size = Pt(10)

        # Cột phải: Thông tin Đề thi & Mã đề
        p_right = cell_right.paragraphs[0]
        p_right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hdr_exam_lbl = "EXAMINATION PAPER" if is_en else "ĐỀ THI KẾT THÚC HỌC PHẦN"
        subj_lbl = "Subject:" if is_en else "Môn thi:"
        r3 = p_right.add_run(f"{hdr_exam_lbl}\n{subj_lbl} {subject}\n")
        r3.bold = True
        r3.font.size = Pt(11)
        dur_line = (
            f"Test Code: {exam_code} | Time allowed: {duration_minutes} mins\n"
            if is_en
            else f"Mã đề thi: {exam_code} | Thời gian: {duration_minutes} phút\n"
        )
        r4 = p_right.add_run(dur_line)
        r4.font.size = Pt(10)
        r5 = p_right.add_run("(No reference materials permitted)" if is_en else "(Thí sinh không được sử dụng tài liệu)")
        r5.italic = True
        r5.font.size = Pt(9)

        doc.add_paragraph()  # Giãn cách

        # Tiêu đề đề thi chính giữa
        p_title = doc.add_paragraph()
        p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_title = p_title.add_run(exam_title.upper())
        r_title.bold = True
        r_title.font.size = Pt(14)

        p_div = doc.add_paragraph("_______________________________________________________________________________")
        p_div.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Phân tách dứt khoát Phần I (OMR) & Phần II (Tự luận/Giấy)
        omr_qs, written_qs, ordered_qs, has_mixed_parts, has_omr_2025 = partition_exam_questions(questions, exam_standard)
        omr_count = len(omr_qs)

        # Danh sách câu hỏi
        answer_keys = []
        last_passage_id = None
        last_section_title = None
        printed_part_i = False
        printed_part_ii = False

        for idx, q in enumerate(ordered_qs, 1):
            q_type = get_question_type(q)
            q_mode = resolve_answer_mode(q, exam_standard)
            is_written = q_mode == "WRITTEN"
            display_num = get_part_aware_question_number(idx, omr_count, is_written, part_numbering_mode)

            if has_mixed_parts and not is_written and not printed_part_i:
                printed_part_i = True
                p_part = doc.add_paragraph()
                p_part.paragraph_format.space_before = Pt(12)
                p_part.paragraph_format.space_after = Pt(4)
                part_i_txt = (
                    f"PART I: OBJECTIVE MULTIPLE CHOICE ({'2025 STANDARD' if has_omr_2025 else 'OMR A–B–C–D'})"
                    if is_en
                    else f"PHẦN I: TRẮC NGHIỆM KHÁCH QUAN ({'CHUẨN BỘ GD&ĐT 2025' if has_omr_2025 else 'TÔ PHIẾU OMR A–B–C–D'})"
                )
                r_part = p_part.add_run(part_i_txt)
                r_part.bold = True
                r_part.font.size = Pt(12)
                last_section_title = None
            elif has_mixed_parts and is_written and not printed_part_ii:
                printed_part_ii = True
                p_part = doc.add_paragraph()
                p_part.paragraph_format.space_before = Pt(14)
                p_part.paragraph_format.space_after = Pt(4)
                r_part = p_part.add_run(
                    "PART II: WRITTEN & CONSTRUCTED RESPONSE"
                    if is_en
                    else "PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY"
                )
                r_part.bold = True
                r_part.font.size = Pt(12)
                last_section_title = None

            raw_sec_title = resolve_section_title(q)
            sec_title = normalize_section_header(raw_sec_title, has_mixed_parts, exam_lang)
            if sec_title and sec_title != last_section_title:
                last_section_title = sec_title
                p_sec = doc.add_paragraph()
                p_sec.paragraph_format.space_before = Pt(10)
                p_sec.paragraph_format.space_after = Pt(4)
                r_sec = p_sec.add_run(sec_title.upper())
                r_sec.bold = True
                r_sec.font.size = Pt(11.5)

            # 1. Hỗ trợ câu hỏi chùm (Reading Passage / Cloze / Case Study): Render khối bài đọc 1 lần
            passage_data = q.get("passageData") or q.get("passage_data")
            if passage_data:
                p_id = passage_data.get("id") or passage_data.get("title")
                if p_id != last_passage_id:
                    last_passage_id = p_id
                    p_pas = doc.add_paragraph()
                    p_pas.paragraph_format.space_before = Pt(10)
                    p_pas.paragraph_format.space_after = Pt(4)
                    p_pas.paragraph_format.left_indent = Inches(0.2)
                    pas_prefix = "SHARED PASSAGE / CONTEXT:" if is_en else "BÀI ĐỌC / TÌNH HUỐNG DÙNG CHUNG:"
                    r_pas_h = p_pas.add_run(f"{pas_prefix} {clean_latex_to_text(str(passage_data.get('title', '')))}\n")
                    r_pas_h.bold = True
                    r_pas_h.font.size = Pt(10.5)
                    r_pas_c = p_pas.add_run(clean_latex_to_text(passage_data.get("content", "")))
                    r_pas_c.italic = True
                    r_pas_c.font.size = Pt(10)

            p_q = doc.add_paragraph()
            p_q.paragraph_format.space_before = Pt(8)
            p_q.paragraph_format.space_after = Pt(4)
            
            r_num = p_q.add_run(f"Question {display_num}: " if is_en else f"Câu {display_num}: ")
            r_num.bold = True
            raw_q_text = q.get("question") or q.get("question_text") or ""
            q_text = clean_latex_to_text(raw_q_text)
            p_q.add_run(q_text)

            # Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi
            cls._insert_question_diagram(doc, q)

            # 2. Xử lý đồng bộ theo (QuestionType × AnswerMode)
            statements = q.get("statements") or []
            options = q.get("options", [])

            if q_type == "TRUE_FALSE_GROUP" or statements:
                for stmt in statements:
                    p_stmt = doc.add_paragraph()
                    p_stmt.paragraph_format.left_indent = Inches(0.3)
                    p_stmt.paragraph_format.space_after = Pt(2)
                    s_label = stmt.get("label", "")
                    s_text = clean_latex_to_text(str(stmt.get("text", "")))
                    if q_mode == "WRITTEN":
                        p_stmt.add_run(
                            f"{s_label}) {s_text}     [  ] True   [  ] False"
                            if is_en
                            else f"{s_label}) {s_text}     [  ] Đúng   [  ] Sai"
                        )
                    else:
                        p_stmt.add_run(f"{s_label}) [ T / F ]  {s_text}" if is_en else f"{s_label}) [ Đ / S ]  {s_text}")
            if q_type == "MATCHING":
                left_lines, right_lines, _ = extract_matching_display(q)
                m_table = doc.add_table(rows=max(len(left_lines), len(right_lines), 1) + 1, cols=3)
                m_table.alignment = WD_TABLE_ALIGNMENT.CENTER
                m_table.autofit = False
                col_widths = [Inches(2.7), Inches(0.85), Inches(2.7)]
                m_table.rows[0].cells[0].text = "COLUMN A" if is_en else "CỘT A"
                m_table.rows[0].cells[1].text = ""
                m_table.rows[0].cells[2].text = "COLUMN B" if is_en else "CỘT B"
                for r_i in range(max(len(left_lines), len(right_lines))):
                    row_c = m_table.rows[r_i + 1].cells
                    row_c[0].text = clean_latex_to_text(left_lines[r_i]) if r_i < len(left_lines) else ""
                    row_c[1].text = ""
                    row_c[2].text = clean_latex_to_text(right_lines[r_i]) if r_i < len(right_lines) else ""
                for row in m_table.rows:
                    for c_i, w_in in enumerate(col_widths):
                        row.cells[c_i].width = w_in
                if q_mode == "WRITTEN" and left_lines:
                    p_m_ans = doc.add_paragraph()
                    p_m_ans.paragraph_format.left_indent = Inches(0.3)
                    m_prefix = "Pairs: " if is_en else "Ghi cặp ghép: "
                    p_m_ans.add_run(m_prefix + "  ;  ".join([f"{m_i + 1} - ____" for m_i in range(len(left_lines))]))

            if (q_type in ("SHORT_ANSWER", "GROUP_PASSAGE")) and q_mode != "MCQ_OMR":
                p_sa = doc.add_paragraph()
                p_sa.paragraph_format.left_indent = Inches(0.3)
                p_sa.paragraph_format.space_after = Pt(4)
                if q_mode == "OMR_2025":
                    p_sa.add_run(
                        "Numeric answer (max 4 chars): [___][___][___][___]"
                        if is_en
                        else "Điền kết quả số (tối đa 4 ký tự): [___][___][___][___]"
                    )
                else:
                    p_sa.add_run(
                        "Answer: ____________________________________________"
                        if is_en
                        else "Đáp án / Trả lời: ____________________________________________"
                    )
            elif q_type == "ESSAY" or (q_type == "MULTIPLE_RESPONSE" and q_mode == "WRITTEN"):
                for _ in range(4):
                    p_line = doc.add_paragraph()
                    p_line.paragraph_format.left_indent = Inches(0.25)
                    p_line.paragraph_format.space_after = Pt(2)
                    p_line.add_run(".................................................................................................................................")
            elif q_mode == "MCQ_OMR":
                for opt in options:
                    p_opt = doc.add_paragraph()
                    p_opt.paragraph_format.left_indent = Inches(0.3)
                    p_opt.paragraph_format.space_after = Pt(2)
                    opt_text = format_tf_option_text_for_lang(clean_latex_to_text(str(opt.get('text', ''))), exam_lang)
                    p_opt.add_run(f"{opt.get('label')}. {opt_text}")

            correct_label, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)

            answer_keys.append({
                "idx": display_num,
                "part_prefix": ("P2-" if is_en else "TL-") if (has_mixed_parts and is_written and part_numbering_mode == "restart") else "",
                "label": correct_label,
                "explanation": full_exp
            })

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

            # Bảng ma trận 5 cột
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

            # Phần giải thích chi tiết nếu có yêu cầu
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
                        exp_text = clean_latex_to_text(str(item["explanation"]))
                        p_item_exp.add_run(exp_text)

        # Phiếu trả lời OMR (chỉ dành cho câu OMR; tách riêng phần Tự luận / Điền giấy)
        if include_omr_sheet and has_machine_scorable_omr(ordered_qs, exam_standard):
            written_nums = [
                get_part_aware_question_number(idx, omr_count, True, part_numbering_mode)
                for idx, q in enumerate(ordered_qs, 1)
                if resolve_answer_mode(q, exam_standard) == "WRITTEN"
            ]
            if has_multipart_omr_types(ordered_qs, exam_standard):
                doc.add_page_break()
                p_omr_h = doc.add_paragraph()
                p_omr_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r_omr_h = p_omr_h.add_run(f"PHIẾU TRẢ LỜI TRẮC NGHIỆM (CHUẨN BỘ GD&ĐT 2025) - MÃ ĐỀ {exam_code}")
                r_omr_h.bold = True
                r_omr_h.font.size = Pt(12)

                p_meta = doc.add_paragraph()
                p_meta.add_run(f"Đơn vị: {university} | Khoa: {faculty} | Môn: {subject}\nHọ tên thí sinh: .............................................  SBD: [ ][ ][ ][ ][ ][ ]")
                if written_nums:
                    p_note = doc.add_paragraph()
                    r_note = p_note.add_run(f"Lưu ý đề thi kết hợp: Phần II Tự luận / Làm giấy ({', '.join([f'Câu {n}' for n in written_nums])}) làm trực tiếp trên giấy đề/giấy thi, không tô trên phiếu OMR này.")
                    r_note.italic = True

                for idx, q in enumerate(ordered_qs, 1):
                    q_type = get_question_type(q)
                    q_mode = resolve_answer_mode(q, exam_standard)
                    if q_mode == "WRITTEN":
                        continue
                    p_row = doc.add_paragraph()
                    p_row.paragraph_format.space_before = Pt(2)
                    p_row.paragraph_format.space_after = Pt(2)
                    if q_mode == "OMR_2025" and (q_type == "TRUE_FALSE_GROUP" or q.get("statements")):
                        p_row.add_run(f"Câu {idx:02d} (Đúng/Sai):   a) [Đ] [S]     b) [Đ] [S]     c) [Đ] [S]     d) [Đ] [S]")
                    elif q_mode == "OMR_2025" and q_type == "SHORT_ANSWER":
                        p_row.add_run(f"Câu {idx:02d} (Điền số 2025):   [  ] [  ] [  ] [  ]   (Chỉ tô số: -, ,, 0..9)")
                    else:
                        p_row.add_run(f"Câu {idx:02d}:   ( A )   ( B )   ( C )   ( D )")
            else:
                cls.draw_omr_50_sheet(
                    doc=doc,
                    university=university,
                    faculty=faculty,
                    subject=subject,
                    exam_code=exam_code,
                    is_new_page=True
                )
                if written_nums:
                    p_note = doc.add_paragraph()
                    r_note = p_note.add_run(f"Lưu ý đề thi kết hợp: Phần II Tự luận / Làm trên giấy ({', '.join([f'Câu {n}' for n in written_nums])}) thí sinh làm trực tiếp trên đề / giấy thi viết.")
                    r_note.italic = True

        # Ghi vào bộ nhớ buffer và trả về dạng byte stream
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        return buffer.getvalue()

