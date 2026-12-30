# -*- coding: utf-8 -*-
"""Word exporter image re-encoding (Pillow PNG fallback), diagram insert, and table border helpers."""

from __future__ import annotations

import base64
import io
import os
from typing import Any, Dict, Optional, Tuple

from PIL import Image as PILImage
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches, Pt, RGBColor

from .blueprint_helpers import resolve_image_layout, resolve_image_offset
from .media_security import safe_fetch_image_bytes, safe_resolve_local_media_file


class _WordMediaMixin:
    @classmethod
    def _resolve_image_stream(cls, img_source: Any) -> Optional[Tuple[io.BytesIO, float, float]]:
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

                # 4. Web URL (http/https hoặc path nội bộ trong allowlist, chống SSRF)
                if not raw_bytes:
                    clean_fname = os.path.basename(img_source.split("?")[0]) or "diagram"
                    raw_bytes = safe_fetch_image_bytes(
                        img_source,
                        user_agent="QuizGenAI-WordExporter/1.0",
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
