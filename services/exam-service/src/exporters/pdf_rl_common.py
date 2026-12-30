# -*- coding: utf-8 -*-
"""Shared ReportLab imports and image stream resolver for PDF exporters."""

from __future__ import annotations

import os
import io
import re
import base64
import unicodedata
from xml.sax.saxutils import escape as _rl_xml_escape
from typing import List, Dict, Any, Optional, Tuple
from PIL import Image as PILImage
from fpdf import FPDF
from .media_security import safe_fetch_image_bytes, safe_resolve_local_media_file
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

# Import ReportLab và pypdf độc lập với cơ chế kiểm tra khả dụng an toàn
try:
    import pypdf
    PYPDF_AVAILABLE = True
except Exception:
    pypdf = None
    PYPDF_AVAILABLE = False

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
    clean_fname = "diagram"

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

            # 4. Web URL (http/https hoặc path nội bộ trong allowlist, chống SSRF)
            if not raw_bytes:
                clean_fname = os.path.basename(img_source.split("?")[0]) or "diagram"
                raw_bytes = safe_fetch_image_bytes(
                    img_source,
                    user_agent="QuizGenAI-PDFExporter/1.0",
                    timeout=4.0,
                )

            # 5. File path cục bộ nghiêm ngặt trong allowlist media của document-service
            if not raw_bytes:
                repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
                raw_bytes = safe_resolve_local_media_file(img_source, repo_root)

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
