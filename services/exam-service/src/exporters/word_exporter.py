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
try:
    from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
except ImportError:
    WD_TAB_ALIGNMENT = None
    WD_TAB_LEADER = None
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
    compute_section_aware_numbers,
    detect_exam_language,
    normalize_section_header,
    format_tf_option_text_for_lang,
    resolve_essay_line_config,
    should_use_two_col_options,
)
from .omml_helper import add_formatted_math_runs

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
            pil_img.load()
            clean_mode = "RGBA" if pil_img.mode in ("RGBA", "LA", "P") else "RGB"
            pil_img.convert(clean_mode).save(buf, format="PNG")
            buf.seek(0)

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
        try:
            r_img.add_picture(stream, width=Inches(calc_w), height=Inches(calc_h))
        except Exception:
            try:
                from PIL import Image as PILImage, ImageDraw
                cap_hint = str(
                    q.get("imageCaption") or q.get("image_caption") or q.get("caption") or "So do minh hoa"
                ).strip()[:44]
                ph_img = PILImage.new("RGB", (560, 160), color="#F8FAFC")
                draw = ImageDraw.Draw(ph_img)
                draw.rectangle([(2, 2), (557, 157)], outline="#CBD5E1", width=2)
                draw.text((280, 80), cap_hint or "So do minh hoa", fill="#1E293B", anchor="mm")
                ph_buf = io.BytesIO()
                ph_img.save(ph_buf, format="PNG")
                ph_buf.seek(0)
                r_img.add_picture(ph_buf, width=Inches(min(calc_w, 5.2)), height=Inches(1.5))
            except Exception:
                return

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
    def _set_table_outer_box(cls, table, border_hex: str = "1E293B", sz: str = "12", inner_h_hex: Optional[str] = None):
        """Tạo viền hộp chuẩn Word giống khung đề thi Preview."""
        try:
            tblPr = table._tbl.tblPr
            inside_h = (
                f'<w:insideH w:val="single" w:sz="6" w:space="0" w:color="{inner_h_hex}"/>'
                if inner_h_hex
                else '<w:insideH w:val="none"/>'
            )
            borders = parse_xml(
                f'<w:tblBorders {nsdecls("w")}>'
                f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{border_hex}"/>'
                f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{border_hex}"/>'
                f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{border_hex}"/>'
                f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{border_hex}"/>'
                f'<w:insideV w:val="none"/>'
                f'{inside_h}'
                f'</w:tblBorders>'
            )
            tblPr.append(borders)
        except Exception:
            pass

    @classmethod
    def _clear_table_borders(cls, table):
        try:
            tblPr = table._tbl.tblPr
            borders = parse_xml(
                f'<w:tblBorders {nsdecls("w")}>'
                f'<w:top w:val="none"/><w:bottom w:val="none"/><w:left w:val="none"/><w:right w:val="none"/>'
                f'<w:insideH w:val="none"/><w:insideV w:val="none"/>'
                f'</w:tblBorders>'
            )
            tblPr.append(borders)
        except Exception:
            pass

    @classmethod
    def _set_cell_margins(cls, cell, top=100, bottom=100, left=140, right=140):
        try:
            tcPr = cell._tc.get_or_add_tcPr()
            mar = parse_xml(
                f'<w:tcMar {nsdecls("w")}>'
                f'<w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/>'
                f'<w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/>'
                f'</w:tcMar>'
            )
            tcPr.append(mar)
        except Exception:
            pass

    @classmethod
    def _set_paragraph_bottom_border(cls, paragraph, hex_color: str = "1E293B", sz: str = "12"):
        try:
            pPr = paragraph._p.get_or_add_pPr()
            pbdr = parse_xml(
                f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="{sz}" w:space="3" w:color="{hex_color}"/></w:pBdr>'
            )
            pPr.append(pbdr)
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

        for idx, q in enumerate(ordered_qs, 1):
            q_type = get_question_type(q)
            q_mode = resolve_answer_mode(q, exam_standard)
            is_written = q_mode == "WRITTEN"
            display_num = (
                idx
                if part_numbering_mode == "continuous"
                else section_nums[idx - 1]
            )

            if has_mixed_parts and not preserve_order and not is_written and not printed_part_i:
                printed_part_i = True
                doc.add_paragraph().paragraph_format.space_after = Pt(2)
                b_tbl = doc.add_table(rows=1, cols=1)
                b_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                b_tbl.autofit = False
                b_cell = b_tbl.rows[0].cells[0]
                b_cell.width = Inches(7.0)
                cls._set_cell_background(b_cell, "EFF6FF")
                cls._set_table_outer_box(b_tbl, border_hex="1E40AF", sz="10")
                cls._set_cell_margins(b_cell, top=80, bottom=80, left=140, right=140)
                p_part = b_cell.paragraphs[0]
                p_part.paragraph_format.space_before = Pt(0)
                p_part.paragraph_format.space_after = Pt(0)
                part_i_txt = custom_p1 or (
                    f"PART I: OBJECTIVE MULTIPLE CHOICE ({'2025 STANDARD' if has_omr_2025 else 'OMR SHEET A–B–C–D'})"
                    if is_en
                    else f"PHẦN I: TRẮC NGHIỆM KHÁCH QUAN ({'CHUẨN BỘ GD&ĐT 2025' if has_omr_2025 else 'TÔ PHIẾU OMR A–B–C–D'})"
                )
                r_part = p_part.add_run(part_i_txt)
                r_part.bold = True
                r_part.font.size = Pt(10.5)
                r_part.font.color.rgb = RGBColor(23, 37, 84)
                last_section_title = None
            elif has_mixed_parts and not preserve_order and is_written and not printed_part_ii:
                printed_part_ii = True
                if separate_sheets and printed_part_i:
                    p_sep_end = doc.add_paragraph()
                    p_sep_end.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_sep_end.paragraph_format.space_before = Pt(10)
                    p_sep_end.paragraph_format.space_after = Pt(2)
                    r_sep_end = p_sep_end.add_run(
                        "— END OF PART I (OBJECTIVE MULTIPLE CHOICE SHEET) —"
                        if is_en
                        else "— HẾT PHẦN I (THÍ SINH NỘP LẠI TỜ ĐỀ & PHIẾU TRẮC NGHIỆM KHI HẾT GIỜ PHẦN I) —"
                    )
                    r_sep_end.bold = True
                    r_sep_end.font.size = Pt(9.5)
                    r_sep_end.font.color.rgb = RGBColor(71, 85, 105)
                    doc.add_page_break()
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
                doc.add_paragraph().paragraph_format.space_after = Pt(4)
                b_tbl = doc.add_table(rows=1, cols=1)
                b_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                b_tbl.autofit = False
                b_cell = b_tbl.rows[0].cells[0]
                b_cell.width = Inches(7.0)
                cls._set_cell_background(b_cell, "FFFBEB")
                cls._set_table_outer_box(b_tbl, border_hex="92400E", sz="10")
                cls._set_cell_margins(b_cell, top=80, bottom=80, left=140, right=140)
                p_part = b_cell.paragraphs[0]
                p_part.paragraph_format.space_before = Pt(0)
                p_part.paragraph_format.space_after = Pt(0)
                part_ii_txt = custom_p2 or (
                    "PART II: WRITTEN & CONSTRUCTED RESPONSE"
                    if is_en
                    else "PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY"
                )
                r_part = p_part.add_run(part_ii_txt)
                r_part.bold = True
                r_part.font.size = Pt(10.5)
                r_part.font.color.rgb = RGBColor(69, 26, 3)
                last_section_title = None

            raw_sec_title = resolve_section_title(q)
            sec_title = normalize_section_header(raw_sec_title, has_mixed_parts, exam_lang)
            if sec_title and sec_title != last_section_title:
                last_section_title = sec_title
                p_sec = doc.add_paragraph()
                p_sec.paragraph_format.space_before = Pt(10)
                p_sec.paragraph_format.space_after = Pt(4)
                p_sec.paragraph_format.keep_with_next = True
                cls._set_paragraph_bottom_border(p_sec, hex_color="1E293B", sz="10")
                r_sec = p_sec.add_run(sec_title.upper())
                r_sec.bold = True
                r_sec.font.size = Pt(11)

            # 1. Hỗ trợ câu hỏi chùm (Reading Passage / Cloze / Case Study) kể cả ảnh bài đọc
            passage_data = q.get("passageData") or q.get("passage_data")
            if passage_data:
                p_id = passage_data.get("id") or passage_data.get("title")
                if p_id != last_passage_id:
                    last_passage_id = p_id
                    pas_tbl = doc.add_table(rows=1, cols=1)
                    pas_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                    pas_tbl.autofit = False
                    pas_cell = pas_tbl.rows[0].cells[0]
                    pas_cell.width = Inches(7.0)
                    cls._set_cell_background(pas_cell, "FAF5FF")
                    cls._set_table_outer_box(pas_tbl, border_hex="D8B4FE", sz="8")
                    cls._set_cell_margins(pas_cell, top=90, bottom=90, left=130, right=130)

                    p_pas_h = pas_cell.paragraphs[0]
                    p_pas_h.paragraph_format.space_before = Pt(0)
                    p_pas_h.paragraph_format.space_after = Pt(3)
                    pas_title_txt = passage_data.get("title") or (
                        "Shared Reading Passage / Context" if is_en else "Bài đọc / Tình huống dùng chung"
                    )
                    add_formatted_math_runs(
                        p_pas_h,
                        pas_title_txt,
                        bold=True,
                        font_size_pt=10,
                        color_rgb=RGBColor(88, 28, 135),
                    )

                    p_pas_body = pas_cell.add_paragraph()
                    p_pas_body.paragraph_format.space_before = Pt(0)
                    p_pas_body.paragraph_format.space_after = Pt(2)
                    add_formatted_math_runs(p_pas_body, str(passage_data.get("content", "")), font_size_pt=10)

                    p_img_ref = passage_data.get("imageUrl") or passage_data.get("image_url")
                    if p_img_ref:
                        p_img_res = cls._resolve_image_stream(p_img_ref)
                        if p_img_res:
                            p_stream, pow_px, poh_px = p_img_res
                            p_w = min(5.4, 5.4)
                            p_h = p_w * (poh_px / max(pow_px, 1.0))
                            if p_h > 2.8:
                                p_h = 2.8
                                p_w = p_h / max(poh_px / max(pow_px, 1.0), 0.1)
                            p_pas_img = pas_cell.add_paragraph()
                            p_pas_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            p_pas_img.add_run().add_picture(p_stream, width=Inches(p_w), height=Inches(p_h))

            p_q = doc.add_paragraph()
            p_q.paragraph_format.space_before = Pt(8)
            p_q.paragraph_format.space_after = Pt(3)
            p_q.paragraph_format.keep_with_next = True

            r_num = p_q.add_run(f"Question {display_num}: " if is_en else f"Câu {display_num}: ")
            r_num.bold = True
            r_num.font.size = Pt(10.5)
            q_pts = q.get("points")
            if show_points and q_pts is not None and float(q_pts or 0) > 0:
                pts_val = f"{float(q_pts):g}"
                r_pts = p_q.add_run(f"({pts_val} {'pts' if is_en else 'điểm'}) ")
                r_pts.bold = True
                r_pts.font.size = Pt(9.5)
                r_pts.font.color.rgb = RGBColor(15, 118, 110)
            raw_q_text = q.get("question") or q.get("question_text") or ""
            add_formatted_math_runs(p_q, str(raw_q_text), font_size_pt=10.5)

            # Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi
            cls._insert_question_diagram(doc, q)

            # 2. Xử lý đồng bộ theo (QuestionType × AnswerMode)
            statements = q.get("statements") or []
            options = q.get("options", [])

            if q_type == "TRUE_FALSE_GROUP" or statements:
                for stmt in statements:
                    p_stmt = doc.add_paragraph()
                    p_stmt.paragraph_format.left_indent = Inches(0.25)
                    p_stmt.paragraph_format.space_after = Pt(2)
                    s_label = stmt.get("label", "")
                    s_raw = str(stmt.get("text", ""))
                    if q_mode == "WRITTEN":
                        r_sl = p_stmt.add_run(f"{s_label}) ")
                        r_sl.bold = True
                        add_formatted_math_runs(p_stmt, s_raw, font_size_pt=10)
                        p_stmt.add_run("     [  ] True   [  ] False" if is_en else "     [  ] Đúng   [  ] Sai")
                    else:
                        r_sl = p_stmt.add_run(f"{s_label}) [ {'T / F' if is_en else 'Đ / S'} ]  ")
                        r_sl.bold = True
                        add_formatted_math_runs(p_stmt, s_raw, font_size_pt=10)
            if q_type == "MATCHING":
                left_lines, right_lines, _ = extract_matching_display(q)
                m_table = doc.add_table(rows=max(len(left_lines), len(right_lines), 1) + 1, cols=3)
                m_table.alignment = WD_TABLE_ALIGNMENT.CENTER
                m_table.autofit = False
                col_widths = [Inches(2.7), Inches(0.85), Inches(2.7)]
                m_table.rows[0].cells[0].paragraphs[0].add_run("COLUMN A" if is_en else "CỘT A").bold = True
                m_table.rows[0].cells[1].text = ""
                m_table.rows[0].cells[2].paragraphs[0].add_run("COLUMN B" if is_en else "CỘT B").bold = True
                for r_i in range(max(len(left_lines), len(right_lines))):
                    row_c = m_table.rows[r_i + 1].cells
                    if r_i < len(left_lines):
                        add_formatted_math_runs(row_c[0].paragraphs[0], str(left_lines[r_i]), font_size_pt=9.5)
                    if r_i < len(right_lines):
                        add_formatted_math_runs(row_c[2].paragraphs[0], str(right_lines[r_i]), font_size_pt=9.5)
                for row in m_table.rows:
                    for c_i, w_in in enumerate(col_widths):
                        row.cells[c_i].width = w_in
                if q_mode == "WRITTEN" and left_lines:
                    p_m_ans = doc.add_paragraph()
                    p_m_ans.paragraph_format.left_indent = Inches(0.25)
                    m_prefix = "Pairs: " if is_en else "Ghi cặp ghép: "
                    p_m_ans.add_run(m_prefix + "  ;  ".join([f"{m_i + 1} - ____" for m_i in range(len(left_lines))]))

            if (q_type in ("SHORT_ANSWER", "GROUP_PASSAGE")) and q_mode != "MCQ_OMR":
                if q_mode == "OMR_2025":
                    p_sa = doc.add_paragraph()
                    p_sa.paragraph_format.left_indent = Inches(0.25)
                    p_sa.paragraph_format.space_after = Pt(4)
                    p_sa.add_run(
                        "Numeric answer (max 4 chars): [___][___][___][___]"
                        if is_en
                        else "Điền kết quả số (tối đa 4 ký tự): [___][___][___][___]"
                    )
                else:
                    eff_q = q if (q.get("answerLines") is not None or q.get("answer_lines") is not None) else {**q, "answerLines": 1}
                    line_cnt, spacing_mode, width_pct = resolve_essay_line_config(eff_q)
                    lbl = "Answer:" if is_en else "Đáp án / Trả lời:"
                    # Khổ A4 rộng 8.27 in, lề trái/phải 0.6 in -> vùng in 7.07 in; trừ thụt lề 0.25 in còn 6.82 in
                    tab_pos_in = 0.25 + 6.82 * (width_pct / 100.0)
                    if line_cnt == 0:
                        p_sa_zero = doc.add_paragraph()
                        p_sa_zero.paragraph_format.left_indent = Inches(0.25)
                        p_sa_zero.paragraph_format.space_after = Pt(4)
                        p_sa_zero.add_run(lbl).italic = True
                    elif line_cnt == 1:
                        p_sa = doc.add_paragraph()
                        p_sa.paragraph_format.left_indent = Inches(0.25)
                        p_sa.paragraph_format.space_after = Pt(4)
                        if WD_TAB_ALIGNMENT is not None and WD_TAB_LEADER is not None:
                            p_sa.paragraph_format.tab_stops.add_tab_stop(
                                Inches(max(2.2, tab_pos_in)),
                                WD_TAB_ALIGNMENT.RIGHT,
                                WD_TAB_LEADER.LINES,
                            )
                            p_sa.add_run(f"{lbl} ________\t")
                        else:
                            under_len = max(14, int(52 * (width_pct / 100.0)))
                            p_sa.add_run(f"{lbl} {'_' * under_len}")
                    else:
                        p_sa_lbl = doc.add_paragraph()
                        p_sa_lbl.paragraph_format.left_indent = Inches(0.25)
                        p_sa_lbl.paragraph_format.space_after = Pt(1)
                        p_sa_lbl.add_run(lbl).italic = True
                        gap_pt = 1 if spacing_mode == "compact" else (8 if spacing_mode == "wide" else 3)
                        for _ in range(line_cnt):
                            p_line = doc.add_paragraph()
                            p_line.paragraph_format.left_indent = Inches(0.25)
                            p_line.paragraph_format.space_before = Pt(0)
                            p_line.paragraph_format.space_after = Pt(gap_pt)
                            if WD_TAB_ALIGNMENT is not None and WD_TAB_LEADER is not None:
                                p_line.paragraph_format.tab_stops.add_tab_stop(
                                    Inches(max(2.2, tab_pos_in)),
                                    WD_TAB_ALIGNMENT.RIGHT,
                                    WD_TAB_LEADER.DOTS,
                                )
                                p_line.add_run("........\t")
                            else:
                                dot_len = max(30, int(122 * (width_pct / 100.0)))
                                p_line.add_run("." * dot_len)
            elif q_type == "ESSAY" or (q_type == "MULTIPLE_RESPONSE" and q_mode == "WRITTEN"):
                line_cnt, spacing_mode, width_pct = resolve_essay_line_config(q)
                tab_pos_in = 0.25 + 6.82 * (width_pct / 100.0)
                gap_pt = 1 if spacing_mode == "compact" else (8 if spacing_mode == "wide" else 3)
                for _ in range(line_cnt):
                    p_line = doc.add_paragraph()
                    p_line.paragraph_format.left_indent = Inches(0.25)
                    p_line.paragraph_format.space_before = Pt(0)
                    p_line.paragraph_format.space_after = Pt(gap_pt)
                    if WD_TAB_ALIGNMENT is not None and WD_TAB_LEADER is not None:
                        p_line.paragraph_format.tab_stops.add_tab_stop(
                            Inches(max(2.2, tab_pos_in)),
                            WD_TAB_ALIGNMENT.RIGHT,
                            WD_TAB_LEADER.DOTS,
                        )
                        p_line.add_run("........\t")
                    else:
                        dot_len = max(30, int(122 * (width_pct / 100.0)))
                        p_line.add_run("." * dot_len)
            elif q_mode == "MCQ_OMR" and options:
                if should_use_two_col_options(options):
                    num_rows = (len(options) + 1) // 2
                    opt_tbl = doc.add_table(rows=num_rows, cols=2)
                    opt_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                    opt_tbl.autofit = False
                    cls._clear_table_borders(opt_tbl)
                    for o_idx, opt in enumerate(options):
                        r_idx = o_idx // 2
                        c_idx = o_idx % 2
                        cell = opt_tbl.rows[r_idx].cells[c_idx]
                        cell.width = Inches(3.45)
                        cls._set_cell_margins(cell, top=25, bottom=25, left=140 if c_idx == 0 else 80, right=60)
                        p_o = cell.paragraphs[0]
                        p_o.paragraph_format.space_before = Pt(0)
                        p_o.paragraph_format.space_after = Pt(1)
                        r_lbl = p_o.add_run(f"{opt.get('label', '')}. ")
                        r_lbl.bold = True
                        r_lbl.font.size = Pt(10)
                        opt_raw = format_tf_option_text_for_lang(str(opt.get("text") or ""), exam_lang)
                        add_formatted_math_runs(p_o, opt_raw, font_size_pt=10)
                else:
                    for opt in options:
                        p_opt = doc.add_paragraph()
                        p_opt.paragraph_format.left_indent = Inches(0.25)
                        p_opt.paragraph_format.space_after = Pt(2)
                        r_lbl = p_opt.add_run(f"{opt.get('label', '')}. ")
                        r_lbl.bold = True
                        r_lbl.font.size = Pt(10)
                        opt_raw = format_tf_option_text_for_lang(str(opt.get("text") or ""), exam_lang)
                        add_formatted_math_runs(p_opt, opt_raw, font_size_pt=10)

            correct_label, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)

            answer_keys.append({
                "idx": display_num,
                "part_prefix": ("P2-" if is_en else "TL-") if (has_mixed_parts and is_written and part_numbering_mode == "restart") else "",
                "label": correct_label,
                "explanation": full_exp
            })

        p_end = doc.add_paragraph()
        p_end.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_end.paragraph_format.space_before = Pt(10)
        r_end = p_end.add_run(
            custom_footer
            or (
                "— END OF EXAM (No reference materials permitted) —"
                if is_en
                else "— HẾT (Sinh viên không được sử dụng tài liệu) —"
            )
        )
        r_end.bold = True
        r_end.font.size = Pt(9.5)
        r_end.font.color.rgb = RGBColor(100, 116, 139)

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

