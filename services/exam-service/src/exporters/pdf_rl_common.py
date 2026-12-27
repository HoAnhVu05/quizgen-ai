# -*- coding: utf-8 -*-
"""Shared ReportLab imports and image stream resolver for PDF exporters."""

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
