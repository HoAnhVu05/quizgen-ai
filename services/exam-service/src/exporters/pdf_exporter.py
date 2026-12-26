from __future__ import annotations
import os
import io
import re
import base64
import urllib.request
import unicodedata
from xml.sax.saxutils import escape as _rl_xml_escape
from typing import List, Dict, Any, Optional, Tuple
from PIL import Image as PILImage
from fpdf import FPDF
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
)
from .html_pdf_renderer import (
    build_variant_body_html,
    render_variants_html_document,
    render_html_to_pdf_bytes_chromium,
)

# Import ReportLab với cơ chế kiểm tra khả dụng an toàn
try:
    import reportlab
    from reportlab.lib.pagesizes import A4 as RL_A4
    from reportlab.lib.units import mm as RL_MM
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Image as RLImage,
        Table, TableStyle, PageBreak, KeepTogether, HRFlowable
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors as rl_colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import pypdf
    REPORTLAB_AVAILABLE = True
except Exception:
    REPORTLAB_AVAILABLE = False
    rl_canvas = None
    RL_A4 = None
    RL_MM = None


def _resolve_image_stream(img_source: Any) -> Optional[Tuple[io.BytesIO, float, float]]:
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

            # 2. Base64 Data URI (e.g. data:image/png;base64,...)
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
                            headers={"User-Agent": "QuizGenAI-PDFExporter/1.0"}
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


# ==============================================================================
# REPORTLAB ENGINE: XUẤT ĐỀ THI & PHIẾU OMR 50 CÂU VECTOR CHUẨN A4
# ==============================================================================
class ReportLabExamExporter:
    _font_registered = False
    _active_font = "Helvetica"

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
                if str(r) == code_str[col]:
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
            for row_start in range(0, len(mcq_items), 3):
                ensure_space(7.5)
                row_slice = mcq_items[row_start:row_start + 3]
                for col_i, (q_num, q_obj) in enumerate(row_slice):
                    bx_base = 14 + col_i * 62
                    c.setFont(bold_font, 7.8)
                    c.drawString(bx_base * mm, yt(y_cursor + 4.5), f"Câu {q_num:02d}:")
                    for o_i, lbl in enumerate(["A", "B", "C", "D"]):
                        cx = (bx_base + 18 + o_i * 9.5) * mm
                        cy = yt(y_cursor + 3.5)
                        c.circle(cx, cy, 2.2 * mm, fill=0, stroke=1)
                        c.setFont(font_name, 6.8)
                        c.drawCentredString(cx, cy - 0.8 * mm, lbl)
                y_cursor += 7.0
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
        """
        Sinh tài liệu đề thi PDF hoàn chỉnh bằng ReportLab Platypus:
        - Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi
        - Căn chỉnh kích thước chuẩn lề in A4, giữ nguyên tỷ lệ khung hình
        - Bảng ma trận đáp án 5 cột
        - Ghép Phiếu trả lời trắc nghiệm OMR 50 câu chuẩn thi đại học
        """
        exam_lang = detect_exam_language(questions, subject, exam_title, explicit_lang=exam_language)
        is_en = exam_lang == "en"
        font_name = cls.setup_fonts()
        bold_font = f"{font_name}-Bold" if font_name != "Helvetica" else "Helvetica-Bold"
        italic_font = f"{font_name}-Italic" if font_name != "Helvetica" else "Helvetica-Oblique"

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=RL_A4,
            leftMargin=18 * RL_MM,
            rightMargin=18 * RL_MM,
            topMargin=15 * RL_MM,
            bottomMargin=15 * RL_MM
        )

        styles = getSampleStyleSheet()

        # Styles tùy biến
        style_u_left = ParagraphStyle(
            "ULeft",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=10,
            leading=13,
            alignment=0,
            textColor=rl_colors.HexColor("#0f172a")
        )
        style_f_left = ParagraphStyle(
            "FLeft",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=9,
            leading=12,
            alignment=0,
            textColor=rl_colors.HexColor("#334155")
        )
        style_right_title = ParagraphStyle(
            "RTitle",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=10,
            leading=13,
            alignment=2,
            textColor=rl_colors.HexColor("#0f172a")
        )
        style_right_sub = ParagraphStyle(
            "RSub",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=9,
            leading=12,
            alignment=2,
            textColor=rl_colors.HexColor("#334155")
        )
        style_right_note = ParagraphStyle(
            "RNote",
            parent=styles["Normal"],
            fontName=italic_font,
            fontSize=8,
            leading=11,
            alignment=2,
            textColor=rl_colors.HexColor("#64748b")
        )
        style_exam_title = ParagraphStyle(
            "ExamTitle",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=13,
            leading=16,
            alignment=1,
            textColor=rl_colors.HexColor("#0f172a")
        )
        style_q = ParagraphStyle(
            "QuestionText",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=9.5,
            leading=13.5,
            spaceBefore=6,
            spaceAfter=3,
            textColor=rl_colors.HexColor("#0f172a")
        )
        style_caption = ParagraphStyle(
            "ImageCaption",
            parent=styles["Normal"],
            fontName=italic_font,
            fontSize=8.5,
            leading=11.5,
            alignment=1,
            textColor=rl_colors.HexColor("#64748b"),
            spaceBefore=2,
            spaceAfter=4
        )
        style_opt = ParagraphStyle(
            "OptionText",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=9,
            leading=12.5,
            leftIndent=15,
            spaceBefore=1,
            spaceAfter=1.5,
            textColor=rl_colors.HexColor("#1e293b")
        )
        style_passage_box = ParagraphStyle(
            "PassageBox",
            parent=styles["Normal"],
            fontName=italic_font,
            fontSize=9,
            leading=13,
            textColor=rl_colors.HexColor("#1e293b"),
            spaceBefore=4,
            spaceAfter=4
        )
        style_section_left = ParagraphStyle(
            "SectionLeft",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=10.5,
            leading=14,
            alignment=0,
            textColor=rl_colors.HexColor("#0f172a"),
            spaceBefore=6,
            spaceAfter=3
        )

        story = []
        meta = paper_meta if isinstance(paper_meta, dict) else {}
        separate_sheets = bool(meta.get("separatePartSheets") or meta.get("separate_part_sheets"))

        def _append_rl_header_block() -> None:
            right_hdr_html = (
                f"EXAMINATION PAPER<br/>Subject: {subject}<br/>Test Code: <b>{exam_code}</b> | Time: {duration_minutes} mins<br/><i>(No reference materials permitted)</i>"
                if is_en
                else f"ĐỀ THI KẾT THÚC HỌC PHẦN<br/>Môn thi: {subject}<br/>Mã đề: <b>{exam_code}</b> | Thời gian: {duration_minutes} phút<br/><i>(Thí sinh không được sử dụng tài liệu)</i>"
            )
            header_data = [
                [
                    Paragraph(f"{university.upper()}<br/>{faculty.upper()}<br/>------------------------", style_u_left),
                    Paragraph(right_hdr_html, style_right_title)
                ]
            ]
            # Khổ A4 rộng 595.28 pt, lề 36mm = 102pt -> chiều rộng bảng: 493 pt
            header_table = Table(header_data, colWidths=[250, 243])
            header_table.setStyle(TableStyle([
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('LEFTPADDING', (0, 0), (-1, -1), 0),
                ('RIGHTPADDING', (0, 0), (-1, -1), 0),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ]))
            story.append(header_table)
            story.append(Spacer(1, 4 * RL_MM))
            story.append(Paragraph(exam_title.upper(), style_exam_title))
            story.append(Spacer(1, 2 * RL_MM))
            story.append(HRFlowable(width="100%", thickness=1, color=rl_colors.HexColor("#cbd5e1"), spaceBefore=1, spaceAfter=4 * RL_MM))

        # 1-2. Header + Tiêu đề Đề thi
        _append_rl_header_block()

        # 3. Phân tách Phần I (OMR) và Phần II (Tự luận/Giấy) & danh sách câu hỏi
        omr_qs, written_qs, ordered_qs, has_mixed_parts, has_omr_2025 = partition_exam_questions(questions, exam_standard)
        omr_count = len(omr_qs)

        answer_keys = []
        MAX_IMG_W_PT = 380.0  # ~134 mm, chuẩn lề A4
        MAX_IMG_H_PT = 200.0  # ~70 mm
        last_passage_id = None
        last_section_title = None
        printed_part_i = False
        printed_part_ii = False
        section_nums = compute_section_aware_numbers(
            ordered_qs,
            exam_standard=exam_standard,
            has_mixed_parts=has_mixed_parts,
            exam_lang=exam_lang,
            part_numbering_mode=part_numbering_mode,
        )

        for idx, q in enumerate(ordered_qs, 1):
            q_type = get_question_type(q)
            q_mode = resolve_answer_mode(q, exam_standard)
            is_written = q_mode == "WRITTEN"
            display_num = idx if part_numbering_mode == "continuous" else section_nums[idx - 1]

            if has_mixed_parts and not is_written and not printed_part_i:
                printed_part_i = True
                story.append(Spacer(1, 2 * RL_MM))
                part_label = (
                    f"PART I: OBJECTIVE MULTIPLE CHOICE ({'2025 STANDARD' if has_omr_2025 else 'OMR A–B–C–D'})"
                    if is_en
                    else f"PHẦN I: TRẮC NGHIỆM KHÁCH QUAN ({'CHUẨN BỘ GD&ĐT 2025' if has_omr_2025 else 'TÔ PHIẾU OMR A–B–C–D'})"
                )
                story.append(Paragraph(f"<b>{part_label}</b>", style_exam_title))
                story.append(HRFlowable(width="100%", thickness=1.2, color=rl_colors.HexColor("#1e3a8a"), spaceBefore=1, spaceAfter=2 * RL_MM))
                last_section_title = None
            elif has_mixed_parts and is_written and not printed_part_ii:
                printed_part_ii = True
                if separate_sheets and printed_part_i:
                    story.append(Spacer(1, 3 * RL_MM))
                    story.append(Paragraph(
                        "<i>— END OF PART I —</i>" if is_en else "<i>— HẾT PHẦN I (THÍ SINH NỘP LẠI TỜ TRẮC NGHIỆM) —</i>",
                        style_caption,
                    ))
                    story.append(PageBreak())
                    _append_rl_header_block()
                story.append(Spacer(1, 4 * RL_MM))
                part_ii_lbl = "PART II: WRITTEN &amp; CONSTRUCTED RESPONSE" if is_en else "PHẦN II: TỰ LUẬN &amp; LÀM BÀI TRỰC TIẾP TRÊN GIẤY"
                story.append(Paragraph(f"<b>{part_ii_lbl}</b>", style_exam_title))
                story.append(HRFlowable(width="100%", thickness=1.2, color=rl_colors.HexColor("#92400e"), spaceBefore=1, spaceAfter=2 * RL_MM))
                last_section_title = None

            raw_sec_title = resolve_section_title(q)
            sec_title = normalize_section_header(raw_sec_title, has_mixed_parts, exam_lang)
            if sec_title and sec_title != last_section_title:
                last_section_title = sec_title
                story.append(Spacer(1, 3 * RL_MM))
                story.append(Paragraph(f"<b>{_rl_xml_escape(clean_latex_to_text(sec_title.upper()))}</b>", style_section_left))
                story.append(HRFlowable(width="100%", thickness=0.8, color=rl_colors.HexColor("#1e293b"), spaceBefore=1, spaceAfter=2 * RL_MM))

            # Khối bài đọc dùng chung cho câu hỏi chùm (Reading Comprehension / Cloze / Case Study)
            passage_data = q.get("passageData") or q.get("passage_data")
            if passage_data:
                p_id = passage_data.get("id") or passage_data.get("title")
                if p_id != last_passage_id:
                    last_passage_id = p_id
                    pas_def = "SHARED PASSAGE / CONTEXT" if is_en else "BÀI ĐỌC / TÌNH HUỐNG DÙNG CHUNG"
                    p_title = _rl_xml_escape(clean_latex_to_text(passage_data.get("title", pas_def)))
                    p_content = _rl_xml_escape(clean_latex_to_text(passage_data.get("content", ""))).replace("\n", "<br/>")
                    box_rows = [[
                        Paragraph(f"<b>{pas_def}: {p_title}</b><br/><br/>{p_content}", style_passage_box)
                    ]]
                    p_img_ref = passage_data.get("imageUrl") or passage_data.get("image_url")
                    if p_img_ref:
                        p_res = _resolve_image_stream(p_img_ref)
                        if p_res:
                            p_stream, p_ow, p_oh = p_res
                            pw = min(380.0, float(p_ow or 300))
                            ph = pw * (p_oh / max(p_ow, 1.0))
                            if ph > 180.0:
                                ph = 180.0
                                pw = ph / max(p_oh / max(p_ow, 1.0), 0.1)
                            try:
                                p_rl_img = RLImage(p_stream, width=pw, height=ph)
                                p_rl_img.hAlign = "CENTER"
                                box_rows.append([p_rl_img])
                            except Exception:
                                pass
                    box_table = Table(box_rows, colWidths=[493])
                    box_table.setStyle(TableStyle([
                        ('BACKGROUND', (0, 0), (-1, -1), rl_colors.HexColor("#faf5ff")),
                        ('BOX', (0, 0), (-1, -1), 0.8, rl_colors.HexColor("#d8b4fe")),
                        ('LEFTPADDING', (0, 0), (-1, -1), 10),
                        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
                        ('TOPPADDING', (0, 0), (-1, -1), 8),
                        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                    ]))
                    story.append(Spacer(1, 3 * RL_MM))
                    story.append(box_table)
                    story.append(Spacer(1, 2 * RL_MM))

            q_flowables = []
            raw_q_text = q.get("question") or q.get("question_text") or ""
            q_text = _rl_xml_escape(clean_latex_to_text(raw_q_text)).replace("\n", "<br/>")
            q_prefix = f"Question {display_num}:" if is_en else f"Câu {display_num}:"
            q_flowables.append(Paragraph(f"<b>{q_prefix}</b> {q_text}", style_q))

            # Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi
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
            if img_ref:
                res = _resolve_image_stream(img_ref)
                if res:
                    stream, orig_w, orig_h = res
                    width_pct, align_str = resolve_image_layout(q)
                    offset_pct = resolve_image_offset(q)
                    target_w = 480.0 * (width_pct / 100.0)
                    max_h = 260.0 if width_pct >= 80 else MAX_IMG_H_PT
                    aspect = orig_h / max(orig_w, 1.0)
                    calc_w = target_w
                    calc_h = calc_w * aspect
                    if calc_h > max_h:
                        calc_h = max_h
                        calc_w = calc_h / aspect

                    try:
                        rl_img = RLImage(stream, width=calc_w, height=calc_h)
                        left_pad = max(0.0, (480.0 - calc_w) * (offset_pct / 100.0))
                        q_flowables.append(Spacer(1, 2 * RL_MM))
                        if left_pad > 2.0:
                            pad_tbl = Table([["", rl_img]], colWidths=[left_pad, calc_w], hAlign="LEFT")
                            pad_tbl.setStyle(TableStyle([
                                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                ("TOPPADDING", (0, 0), (-1, -1), 0),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                            ]))
                            q_flowables.append(pad_tbl)
                        else:
                            rl_img.hAlign = "LEFT"
                            q_flowables.append(rl_img)

                        caption = (
                            q.get("imageCaption") or
                            q.get("image_caption") or
                            q.get("caption") or
                            q.get("diagramCaption") or
                            q.get("diagram_caption") or
                            ""
                        )
                        if caption:
                            cap_align_num = 0 if align_str == "left" else (2 if align_str == "right" else 1)
                            cap_style = ParagraphStyle(
                                f"Cap_{idx}",
                                parent=style_caption,
                                alignment=cap_align_num,
                            )
                            q_flowables.append(Paragraph(f"({caption})", cap_style))
                        else:
                            q_flowables.append(Spacer(1, 2 * RL_MM))
                    except Exception:
                        pass

            # Xử lý đồng bộ theo (QuestionType × AnswerMode)
            statements = q.get("statements") or []
            options = q.get("options", [])

            if q_type == "TRUE_FALSE_GROUP" and statements:
                for stmt in statements:
                    s_label = _rl_xml_escape(str(stmt.get("label", "")))
                    s_text = _rl_xml_escape(clean_latex_to_text(str(stmt.get("text", ""))))
                    if q_mode == "WRITTEN":
                        tf_line = (
                            f"<b>{s_label})</b> {s_text} &nbsp;&nbsp;&nbsp; [ &nbsp; ] True &nbsp;&nbsp; [ &nbsp; ] False"
                            if is_en
                            else f"<b>{s_label})</b> {s_text} &nbsp;&nbsp;&nbsp; [ &nbsp; ] Đúng &nbsp;&nbsp; [ &nbsp; ] Sai"
                        )
                        q_flowables.append(Paragraph(tf_line, style_opt))
                    else:
                        q_flowables.append(Paragraph(f"<b>{s_label})</b> [ {'T / F' if is_en else 'Đ / S'} ] &nbsp;&nbsp; {s_text}", style_opt))
            if q_type == "MATCHING":
                left_lines, right_lines, _ = extract_matching_display(q)
                col_a_lbl = "<b>COLUMN A</b>" if is_en else "<b>CỘT A</b>"
                col_b_lbl = "<b>COLUMN B</b>" if is_en else "<b>CỘT B</b>"
                m_rows = [[Paragraph(col_a_lbl, style_opt), Paragraph("", style_opt), Paragraph(col_b_lbl, style_opt)]]
                for r_i in range(max(len(left_lines), len(right_lines))):
                    l_txt = _rl_xml_escape(clean_latex_to_text(left_lines[r_i])) if r_i < len(left_lines) else ""
                    r_txt = _rl_xml_escape(clean_latex_to_text(right_lines[r_i])) if r_i < len(right_lines) else ""
                    m_rows.append([Paragraph(l_txt, style_opt), Paragraph("", style_opt), Paragraph(r_txt, style_opt)])
                m_table = Table(m_rows, colWidths=[205, 70, 205])
                m_table.setStyle(TableStyle([
                    ('BOX', (0, 0), (0, -1), 0.5, rl_colors.HexColor("#cbd5e1")),
                    ('INNERGRID', (0, 0), (0, -1), 0.4, rl_colors.HexColor("#e2e8f0")),
                    ('BOX', (2, 0), (2, -1), 0.5, rl_colors.HexColor("#cbd5e1")),
                    ('INNERGRID', (2, 0), (2, -1), 0.4, rl_colors.HexColor("#e2e8f0")),
                    ('BACKGROUND', (0, 0), (0, 0), rl_colors.HexColor("#f1f5f9")),
                    ('BACKGROUND', (2, 0), (2, 0), rl_colors.HexColor("#f1f5f9")),
                    ('TOPPADDING', (0, 0), (-1, -1), 4),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ]))
                q_flowables.append(Spacer(1, 2 * RL_MM))
                q_flowables.append(m_table)
                if q_mode == "WRITTEN" and left_lines:
                    q_flowables.append(Spacer(1, 1.5 * RL_MM))
                    fill_str = " &nbsp;;&nbsp; ".join([f"{m_i + 1} - ____" for m_i in range(len(left_lines))])
                    q_flowables.append(Paragraph(f"<i>{'Pairs:' if is_en else 'Ghi cặp ghép:'}</i> {fill_str}", style_opt))

            if (q_type in ("SHORT_ANSWER", "GROUP_PASSAGE")) and q_mode != "MCQ_OMR":
                if q_mode == "OMR_2025":
                    sa_prompt = (
                        "<i>Numeric answer (max 4 chars):</i> [___][___][___][___]"
                        if is_en
                        else "<i>Điền kết quả số (tối đa 4 ký tự):</i> [___][___][___][___]"
                    )
                    q_flowables.append(Paragraph(sa_prompt, style_opt))
                else:
                    line_cnt, spacing_mode, width_pct = resolve_essay_line_config(q)
                    if line_cnt <= 1:
                        dot_count = max(14, int(46 * (width_pct / 100.0)))
                        q_flowables.append(Paragraph(f"<i>{'Answer:' if is_en else 'Đáp án / Trả lời:'}</i> {'_' * dot_count}", style_opt))
                    else:
                        dot_count = max(25, int(115 * (width_pct / 100.0)))
                        gap_mm = 1.0 if spacing_mode == "compact" else (3.5 if spacing_mode == "wide" else 1.8)
                        q_flowables.append(Paragraph(f"<i>{'Answer:' if is_en else 'Đáp án / Trả lời:'}</i>", style_opt))
                        for _ in range(line_cnt):
                            q_flowables.append(Paragraph("." * dot_count, style_opt))
                            if gap_mm > 1.2:
                                q_flowables.append(Spacer(1, gap_mm * RL_MM))
            elif q_type == "ESSAY" or (q_type == "MULTIPLE_RESPONSE" and q_mode == "WRITTEN"):
                line_cnt, spacing_mode, width_pct = resolve_essay_line_config(q)
                dot_count = max(25, int(115 * (width_pct / 100.0)))
                gap_mm = 0.5 if spacing_mode == "compact" else (3.5 if spacing_mode == "wide" else 1.5)
                for _ in range(line_cnt):
                    q_flowables.append(Paragraph("." * dot_count, style_opt))
                    if gap_mm > 0.8:
                        q_flowables.append(Spacer(1, gap_mm * RL_MM))
            elif q_mode == "MCQ_OMR":
                for opt in options:
                    opt_label = _rl_xml_escape(str(opt.get("label", "A")))
                    raw_opt_text = opt.get("text", "")
                    opt_text = _rl_xml_escape(format_tf_option_text_for_lang(clean_latex_to_text(str(raw_opt_text)), exam_lang))
                    q_flowables.append(Paragraph(f"<b>{opt_label}.</b> {opt_text}", style_opt))

            correct_label, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)

            q_flowables.append(Spacer(1, 2 * RL_MM))
            story.append(KeepTogether(q_flowables))

            answer_keys.append({
                "idx": display_num,
                "part_prefix": ("P2-" if is_en else "TL-") if (has_mixed_parts and is_written and part_numbering_mode == "restart") else "",
                "label": correct_label,
                "explanation": full_exp
            })

        # 4. Phụ lục: Bảng đáp án chuẩn
        if include_answer_key and answer_keys:
            story.append(PageBreak())
            story.append(Paragraph(
                f"ANSWER KEY - TEST CODE {exam_code}" if is_en else f"BẢNG ĐÁP ÁN CHUẨN - MÃ ĐỀ {exam_code}",
                style_exam_title,
            ))
            story.append(Spacer(1, 4 * RL_MM))

            # Bảng ma trận 5 cột
            table_rows = [["Q - Key" if is_en else "Câu - ĐA"] * 5]
            curr_row = []
            for item in answer_keys:
                q_word = "Q" if is_en else "Câu "
                curr_row.append(f"{item.get('part_prefix', '')}{q_word}{item['idx']}: {item['label']}")
                if len(curr_row) == 5:
                    table_rows.append(curr_row)
                    curr_row = []
            if curr_row:
                while len(curr_row) < 5:
                    curr_row.append("")
                table_rows.append(curr_row)

            ans_table = Table(table_rows, colWidths=[98] * 5)
            ans_table.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, -1), font_name),
                ('FONTSIZE', (0, 0), (-1, -1), 8.5),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('BACKGROUND', (0, 0), (-1, 0), rl_colors.HexColor("#e2e8f0")),
                ('TEXTCOLOR', (0, 0), (-1, 0), rl_colors.HexColor("#0f172a")),
                ('FONTNAME', (0, 0), (-1, 0), bold_font),
                ('GRID', (0, 0), (-1, -1), 0.5, rl_colors.HexColor("#cbd5e1")),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [rl_colors.white, rl_colors.HexColor("#f8fafc")]),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ]))
            story.append(ans_table)

            if include_explanation:
                story.append(Spacer(1, 6 * RL_MM))
                story.append(Paragraph(
                    "DETAILED EXPLANATIONS & REFERENCES" if is_en else "HƯỚNG DẪN GIẢI CHI TIẾT & CĂN CỨ HỌC THUẬT",
                    style_right_title,
                ))
                story.append(Spacer(1, 2 * RL_MM))
                for item in answer_keys:
                    if item.get("explanation"):
                        exp_text = _rl_xml_escape(clean_latex_to_text(str(item["explanation"])))
                        exp_hdr = (
                            f"{item.get('part_prefix', '')}Question {item['idx']} (Answer {item['label']}):"
                            if is_en
                            else f"{item.get('part_prefix', '')}Câu {item['idx']} (Đáp án {item['label']}):"
                        )
                        p_exp = Paragraph(f"<b>{_rl_xml_escape(exp_hdr)}</b> {exp_text}", style_q)
                        story.append(p_exp)

        doc.build(story)
        buf.seek(0)
        exam_bytes = buf.getvalue()

        # 5. Nếu có yêu cầu Phiếu OMR và đề có câu hỏi tô máy: ghép phiếu OMR vào cuối PDF bằng pypdf (ẩn với đề 100% Tự luận)
        if include_omr_sheet and has_machine_scorable_omr(ordered_qs, exam_standard):
            try:
                omr_bytes = cls.generate_omr_50_pdf(
                    university=university,
                    faculty=faculty,
                    subject=subject,
                    exam_code=exam_code,
                    questions=ordered_qs,
                    exam_standard=exam_standard,
                )
                writer = pypdf.PdfWriter()
                exam_reader = pypdf.PdfReader(io.BytesIO(exam_bytes))
                for page in exam_reader.pages:
                    writer.add_page(page)

                omr_reader = pypdf.PdfReader(io.BytesIO(omr_bytes))
                for page in omr_reader.pages:
                    writer.add_page(page)

                merged_buf = io.BytesIO()
                writer.write(merged_buf)
                merged_buf.seek(0)
                return merged_buf.getvalue()
            except Exception:
                return exam_bytes

        return exam_bytes


# ==============================================================================
# FPDF2 FALLBACK ENGINE (DUAL ENGINE ARCHITECTURE)
# ==============================================================================
class FPDFExamExporter:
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

    @classmethod
    def generate_pdf(
        cls,
        exam_title: str,
        subject: str,
        exam_code: str,
        questions: List[Dict[str, Any]],
        university: str,
        faculty: str,
        duration_minutes: int = 60,
        include_answer_key: bool = True,
        include_explanation: bool = False,
        include_omr_sheet: bool = False,
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        exam_language: Optional[str] = None,
        paper_meta: Optional[Dict[str, Any]] = None,
    ) -> bytes:
        exam_lang = detect_exam_language(questions, subject, exam_title, explicit_lang=exam_language)
        is_en = exam_lang == "en"
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_margins(left=18, top=18, right=18)
        pdf.add_page()

        font_name = cls._setup_fonts(pdf)

        cls._set_font_safe(pdf, font_name, "B", 10)
        pdf.cell(90, 5, cls._sanitize_text(university.upper(), font_name), ln=0, align="L")
        pdf.cell(85, 5, cls._sanitize_text("EXAMINATION PAPER" if is_en else "ĐỀ THI KẾT THÚC HỌC PHẦN", font_name), ln=1, align="R")

        cls._set_font_safe(pdf, font_name, "", 9)
        pdf.cell(90, 5, cls._sanitize_text(faculty.upper(), font_name), ln=0, align="L")
        pdf.cell(85, 5, cls._sanitize_text(f"{'Subject' if is_en else 'Môn thi'}: {subject}", font_name), ln=1, align="R")

        pdf.cell(90, 5, "--------------------------------", ln=0, align="L")
        cls._set_font_safe(pdf, font_name, "B", 9)
        pdf.cell(85, 5, cls._sanitize_text(f"{'Code' if is_en else 'Mã đề'}: {exam_code} | {'Time' if is_en else 'Thời gian'}: {duration_minutes} {'mins' if is_en else 'phút'}", font_name), ln=1, align="R")

        cls._set_font_safe(pdf, font_name, "I", 8)
        pdf.cell(175, 4, cls._sanitize_text("(No reference materials permitted)" if is_en else "(Thí sinh không được sử dụng tài liệu)", font_name), ln=1, align="R")
        pdf.ln(4)

        cls._set_font_safe(pdf, font_name, "B", 13)
        pdf.cell(175, 8, cls._sanitize_text(exam_title.upper(), font_name), ln=1, align="C")
        pdf.line(18, pdf.get_y(), 193, pdf.get_y())
        pdf.ln(5)

        omr_qs, _, ordered_qs, has_mixed_parts, has_omr_2025 = partition_exam_questions(questions, exam_standard)
        omr_count = len(omr_qs)
        answer_keys = []
        MAX_W_MM = 135.0
        MAX_H_MM = 72.0
        last_passage_id = None
        last_section_title = None
        printed_part_i = False
        printed_part_ii = False
        section_nums = compute_section_aware_numbers(
            ordered_qs,
            exam_standard=exam_standard,
            has_mixed_parts=has_mixed_parts,
            exam_lang=exam_lang,
            part_numbering_mode=part_numbering_mode,
        )

        for idx, q in enumerate(ordered_qs, 1):
            q_type = get_question_type(q)
            q_mode = resolve_answer_mode(q, exam_standard)
            is_written = q_mode == "WRITTEN"
            display_num = idx if part_numbering_mode == "continuous" else section_nums[idx - 1]

            if has_mixed_parts and not is_written and not printed_part_i:
                printed_part_i = True
                cls._set_font_safe(pdf, font_name, "B", 11)
                pdf.ln(2)
                p1_hdr = f"PART I: OBJECTIVE MULTIPLE CHOICE ({'2025 STANDARD' if has_omr_2025 else 'OMR A-B-C-D'})" if is_en else f"PHẦN I: TRẮC NGHIỆM KHÁCH QUAN ({'CHUẨN 2025' if has_omr_2025 else 'TÔ OMR A-B-C-D'})"
                pdf.multi_cell(175, 6, cls._sanitize_text(p1_hdr, font_name))
                last_section_title = None
            elif has_mixed_parts and is_written and not printed_part_ii:
                printed_part_ii = True
                cls._set_font_safe(pdf, font_name, "B", 11)
                pdf.ln(3)
                pdf.multi_cell(175, 6, cls._sanitize_text("PART II: WRITTEN & CONSTRUCTED RESPONSE" if is_en else "PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY", font_name))
                last_section_title = None

            sec_title = normalize_section_header(resolve_section_title(q), has_mixed_parts, exam_lang)
            if sec_title and sec_title != last_section_title:
                last_section_title = sec_title
                cls._set_font_safe(pdf, font_name, "B", 10.5)
                pdf.ln(2)
                pdf.multi_cell(175, 6, cls._sanitize_text(sec_title.upper(), font_name))
                pdf.line(18, pdf.get_y(), 193, pdf.get_y())
                pdf.ln(2)

            passage_data = q.get("passageData") or q.get("passage_data")
            if passage_data:
                p_id = passage_data.get("id") or passage_data.get("title")
                if p_id != last_passage_id:
                    last_passage_id = p_id
                    pas_def = "SHARED PASSAGE" if is_en else "BÀI ĐỌC DÙNG CHUNG"
                    p_title = passage_data.get("title", pas_def)
                    p_content = passage_data.get("content", "")
                    cls._set_font_safe(pdf, font_name, "B", 9.5)
                    pdf.set_fill_color(248, 250, 252)
                    pdf.multi_cell(175, 5, cls._sanitize_text(f"{pas_def}: {p_title}", font_name), border=1, fill=True)
                    cls._set_font_safe(pdf, font_name, "I", 9)
                    pdf.multi_cell(175, 4.5, cls._sanitize_text(p_content, font_name), border=1, fill=True)
                    pdf.ln(3)

            q_text = q.get("question") or q.get("question_text") or ""
            options = q.get("options", [])
            statements = q.get("statements") or []
            correct_id = q.get("correct_answer_id") or q.get("correctAnswerId")

            cls._set_font_safe(pdf, font_name, "B", 10)
            pdf.write(5, cls._sanitize_text(f"Question {display_num}: " if is_en else f"Câu {display_num}: ", font_name))
            cls._set_font_safe(pdf, font_name, "", 10)
            pdf.write(5, cls._sanitize_text(q_text, font_name))
            pdf.ln(6)

            # Tự động chèn hình vẽ sơ đồ vào ngay dưới nội dung câu hỏi (FPDF2)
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
            if img_ref:
                res = _resolve_image_stream(img_ref)
                if res:
                    stream, orig_w, orig_h = res
                    width_pct, align_str = resolve_image_layout(q)
                    offset_pct = resolve_image_offset(q)
                    target_w_mm = 174.0 * (width_pct / 100.0)
                    max_h_mm = 90.0 if width_pct >= 80 else MAX_H_MM
                    aspect = orig_h / max(orig_w, 1.0)
                    calc_w = target_w_mm
                    calc_h = calc_w * aspect
                    if calc_h > max_h_mm:
                        calc_h = max_h_mm
                        calc_w = calc_h / aspect

                    # Kiểm tra ngắt trang nếu hình tràn mép dưới A4
                    if pdf.get_y() + calc_h > 275:
                        pdf.add_page()

                    img_x = 18.0 + max(0.0, (174.0 - calc_w) * (offset_pct / 100.0))
                    cap_align = "L" if offset_pct <= 20 else ("R" if offset_pct >= 80 else "C")

                    try:
                        pdf.image(stream, x=img_x, y=pdf.get_y(), w=calc_w, h=calc_h)
                        pdf.set_y(pdf.get_y() + calc_h + 2)

                        caption = (
                            q.get("imageCaption") or
                            q.get("image_caption") or
                            q.get("caption") or
                            q.get("diagramCaption") or
                            q.get("diagram_caption") or
                            ""
                        )
                        if caption:
                            cls._set_font_safe(pdf, font_name, "I", 8.5)
                            pdf.cell(175, 4, cls._sanitize_text(f"({caption})", font_name), ln=1, align=cap_align)
                            pdf.ln(2)
                    except Exception:
                        pass

            if q_type == "TRUE_FALSE_GROUP" or statements:
                for stmt in statements:
                    s_label = stmt.get("label", "")
                    s_text = stmt.get("text", "")
                    pdf.set_x(25)
                    cls._set_font_safe(pdf, font_name, "", 9.5)
                    if q_mode == "WRITTEN":
                        suffix = f"{s_label}) {s_text}   [  ] True  [  ] False" if is_en else f"{s_label}) {s_text}   [  ] Đúng  [  ] Sai"
                    else:
                        suffix = f"{s_label}) [ {'T / F' if is_en else 'Đ / S'} ]  {s_text}"
                    pdf.cell(165, 5, cls._sanitize_text(suffix, font_name), ln=1)
            if q_type == "MATCHING":
                left_lines, right_lines, _ = extract_matching_display(q)
                cls._set_font_safe(pdf, font_name, "", 9)
                for r_i in range(max(len(left_lines), len(right_lines))):
                    l_t = left_lines[r_i] if r_i < len(left_lines) else ""
                    r_t = right_lines[r_i] if r_i < len(right_lines) else ""
                    pdf.set_x(22)
                    pdf.multi_cell(170, 5, cls._sanitize_text(f"{l_t}   |   {r_t}", font_name))
            if (q_type in ("SHORT_ANSWER", "GROUP_PASSAGE")) and q_mode != "MCQ_OMR":
                pdf.set_x(25)
                cls._set_font_safe(pdf, font_name, "", 9.5)
                pdf.cell(165, 6, cls._sanitize_text("Answer: _______________________________" if is_en else "Đáp án: _______________________________", font_name), ln=1)
            elif q_type == "ESSAY" or (q_type == "MULTIPLE_RESPONSE" and q_mode == "WRITTEN"):
                cls._set_font_safe(pdf, font_name, "", 9)
                for _ in range(4):
                    pdf.set_x(22)
                    pdf.cell(170, 5, "................................................................................", ln=1)
            elif q_mode == "MCQ_OMR":
                for opt in options:
                    opt_label = opt.get("label", "A")
                    opt_text = format_tf_option_text_for_lang(str(opt.get("text", "")), exam_lang)
                    pdf.set_x(25)
                    cls._set_font_safe(pdf, font_name, "", 9.5)
                    pdf.cell(165, 5, cls._sanitize_text(f"{opt_label}. {opt_text}", font_name), ln=1)

            correct_label, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)

            pdf.ln(3)

            answer_keys.append({
                "idx": display_num,
                "part_prefix": ("P2-" if is_en else "TL-") if (has_mixed_parts and is_written and part_numbering_mode == "restart") else "",
                "label": correct_label,
                "explanation": full_exp
            })

        if include_answer_key and answer_keys:
            pdf.add_page()
            cls._set_font_safe(pdf, font_name, "B", 13)
            pdf.cell(175, 8, cls._sanitize_text(f"ANSWER KEY - TEST CODE {exam_code}" if is_en else f"BẢNG ĐÁP ÁN CHUẨN - MÃ ĐỀ {exam_code}", font_name), ln=1, align="C")
            pdf.ln(4)

            col_width = 35
            cls._set_font_safe(pdf, font_name, "B", 9)
            pdf.set_fill_color(230, 235, 245)
            for _ in range(5):
                pdf.cell(col_width, 7, cls._sanitize_text("Q - Key" if is_en else "Câu - ĐA", font_name), border=1, align="C", fill=True)
            pdf.ln(7)

            cls._set_font_safe(pdf, font_name, "", 9)
            for i in range(0, len(answer_keys), 5):
                chunk = answer_keys[i:i+5]
                for item in chunk:
                    q_word = "Q" if is_en else "Câu "
                    text_cell = cls._sanitize_text(f"{item.get('part_prefix', '')}{q_word}{item['idx']}: {item['label']}", font_name)
                    pdf.cell(col_width, 6, text_cell, border=1, align="C")
                if len(chunk) < 5:
                    for _ in range(5 - len(chunk)):
                        pdf.cell(col_width, 6, "", border=1)
                pdf.ln(6)

            if include_explanation:
                pdf.ln(8)
                cls._set_font_safe(pdf, font_name, "B", 11)
                pdf.cell(175, 6, cls._sanitize_text("DETAILED EXPLANATIONS" if is_en else "HƯỚNG DẪN GIẢI CHI TIẾT", font_name), ln=1)
                cls._set_font_safe(pdf, font_name, "", 9)
                for item in answer_keys:
                    if item.get("explanation"):
                        exp_hdr = (
                            f"{item.get('part_prefix', '')}Question {item['idx']} (Answer {item['label']}):"
                            if is_en
                            else f"{item.get('part_prefix', '')}Câu {item['idx']} (Đáp án {item['label']}):"
                        )
                        exp_str = cls._sanitize_text(f"{exp_hdr} {item['explanation']}", font_name)
                        pdf.multi_cell(175, 5, exp_str)
                        pdf.ln(2)

        if include_omr_sheet and has_machine_scorable_omr(ordered_qs, exam_standard):
            cls.draw_omr_50_sheet(pdf, font_name, university, faculty, subject, exam_code)

        out = pdf.output()
        if isinstance(out, (bytes, bytearray)):
            return bytes(out)
        return str(out).encode("latin-1")


# ==============================================================================
# MAIN FACADE: PDFExamExporter (DUAL-ENGINE ORCHESTRATOR)
# ==============================================================================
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
                )
                if REPORTLAB_AVAILABLE:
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
        if REPORTLAB_AVAILABLE:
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
