# -*- coding: utf-8 -*-
"""DOCX and TXT parsing mixin."""
from __future__ import annotations
import gc, hashlib, io, os, re, unicodedata
from typing import Any, Callable, Dict, List, Optional
try:
    from pypdf import PdfReader
    from pypdf.errors import FileNotDecryptedError, PdfReadError
except ImportError:
    PdfReader = None
    PdfReadError = Exception
    FileNotDecryptedError = Exception
try:
    import docx
except ImportError:
    docx = None
try:
    from .docx_semantic_helper import (
        count_docx_unsupported_mathtype, extract_docx_embedded_images,
        extract_docx_footnotes_and_endnotes, extract_docx_paragraph_with_omml,
        extract_docx_smartart_blocks, extract_docx_style_font_map,
    )
    from .font_engine import UniversalFontEngine
    from .ocr_helper import ocr_pdf_pages, ocr_scanned_pdf, repair_hard_pages_with_selective_vision
    from .pdf_semantic_helper import (
        assess_page_selective_vision_need, extract_pdf_tables_with_bboxes,
        extract_pdf_vector_diagrams, is_bbox_inside_any, match_nearest_caption_from_blocks,
    )
    from .vietnamese_lexical_scorer import VietnameseLexicalScorer
except ImportError:
    from docx_semantic_helper import (
        count_docx_unsupported_mathtype, extract_docx_embedded_images,
        extract_docx_footnotes_and_endnotes, extract_docx_paragraph_with_omml,
        extract_docx_smartart_blocks, extract_docx_style_font_map,
    )
    from font_engine import UniversalFontEngine
    from ocr_helper import ocr_pdf_pages, ocr_scanned_pdf, repair_hard_pages_with_selective_vision
    from pdf_semantic_helper import (
        assess_page_selective_vision_need, extract_pdf_tables_with_bboxes,
        extract_pdf_vector_diagrams, is_bbox_inside_any, match_nearest_caption_from_blocks,
    )
    from vietnamese_lexical_scorer import VietnameseLexicalScorer

from .parser_fonts_lines import DocumentProcessingCancelled

def _dp():
    from .parser import DocumentParser
    return DocumentParser

class _ParserDocxMixin:
    @staticmethod
    def parse_txt(file_bytes: bytes) -> List[Dict[str, Any]]:
        """Bóc tách tệp văn bản thuần (.txt) theo chuẩn UTF-8 / CP1258 và đóng gói thành trang giả lập."""
        decoded_text = ""
        for enc in ("utf-8-sig", "utf-8", "cp1258", "latin-1"):
            try:
                decoded_text = file_bytes.decode(enc)
                break
            except Exception:
                continue
        if not decoded_text.strip():
            raise ValueError("Tệp văn bản (.txt) rỗng hoặc không chứa nội dung hợp lệ.")
        blocks: List[str] = []
        for para in re.split(r"\r?\n\s*\r?\n", decoded_text):
            cleaned = _dp()._clean_text(para, skip_heuristic_repair=True)
            if cleaned:
                blocks.append(cleaned)
        if not blocks:
            cleaned_full = _dp()._clean_text(decoded_text, skip_heuristic_repair=True)
            if cleaned_full:
                blocks = [cleaned_full]
        if not blocks:
            raise ValueError("Tệp văn bản (.txt) không chứa nội dung có thể trích xuất.")
        return _dp()._pack_blocks_into_pseudo_pages(blocks)

    @staticmethod
    def parse_docx(
        file_bytes: bytes,
        extract_images_dir: Any = None,
        document_id: str = "doc",
        scan_language: str = "auto",
        progress_cb: Any = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        max_ocr_pages: Optional[int] = None,
        max_ocr_seconds: Optional[float] = None,
        warnings_out: Optional[List[str]] = None,
        meta_out: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Bóc tách file Word (.docx) theo đúng thứ tự đọc (Paragraph + Table đan xen + bảng lồng),
        giải mã legacy font từng run & Style + OMML Equation -> LaTeX + TextBox + Footnote/Endnote + SmartArt,
        hỗ trợ OCR fallback cả file Word chỉ chứa ảnh lẫn file Word ít chữ nhiều ảnh scan,
        và cảnh báo công thức MathType cũ (.wmf/.emf) không dịch được.
        """
        if docx is None:
            raise ValueError("Thiếu thư viện python-docx để đọc tệp Word.")
        try:
            doc = docx.Document(io.BytesIO(file_bytes))
        except Exception as e:
            raise ValueError(f"Tệp DOCX bị lỗi cấu trúc hoặc không phải định dạng Word hợp lệ: {str(e)}")

        style_fonts, default_font = extract_docx_style_font_map(doc)
        full_text_blocks: List[str] = []
        rel_parts_body = getattr(getattr(doc, "part", None), "related_parts", None) or {}
        sha_to_block_idx: Dict[str, int] = {}

        def _record_element_image_positions(xml_el: Any, block_idx_val: int) -> None:
            if xml_el is None or not isinstance(rel_parts_body, dict):
                return
            try:
                for node in xml_el.iter():
                    attrib = getattr(node, "attrib", None) or {}
                    for attr_k, attr_v in attrib.items():
                        if not attr_v:
                            continue
                        low_k = str(attr_k).lower()
                        if not (low_k.endswith("}embed") or low_k.endswith("}id") or low_k in ("r:embed", "r:id")):
                            continue
                        rp = rel_parts_body.get(str(attr_v))
                        if rp is None:
                            continue
                        ct = str(getattr(rp, "content_type", "") or "").lower()
                        blob = getattr(rp, "blob", None)
                        if ct.startswith("image/") and blob:
                            sha16 = hashlib.sha256(blob).hexdigest()[:16]
                            sha_to_block_idx.setdefault(sha16, block_idx_val)
            except Exception:
                pass

        body = getattr(getattr(doc, "element", None), "body", None)
        if body is not None:
            para_map = {p._element: p for p in doc.paragraphs}
            table_map = {t._element: t for t in doc.tables}
            for child in body:
                if cancel_check and cancel_check():
                    raise DocumentProcessingCancelled("Đã dừng xử lý theo yêu cầu người dùng")
                _record_element_image_positions(child, len(full_text_blocks))
                if child in para_map:
                    para = para_map[child]
                    clean_para = _dp()._extract_docx_paragraph_text(
                        para,
                        style_fonts=style_fonts,
                        default_font=default_font,
                    )
                    if clean_para:
                        style_name = str(getattr(getattr(para, "style", None), "name", "") or "").lower()
                        if style_name.startswith("heading") and not re.match(r"^(?:#+|chương|phần|bài)\b", clean_para, re.IGNORECASE):
                            level = 2
                            m_lvl = re.search(r"(\d+)", style_name)
                            if m_lvl:
                                level = max(1, min(4, int(m_lvl.group(1))))
                            clean_para = f"{'#' * level} {clean_para}"
                        full_text_blocks.append(clean_para)
                elif child in table_map:
                    md_table = _dp()._extract_docx_table_markdown(
                        table_map[child],
                        style_fonts=style_fonts,
                        default_font=default_font,
                    )
                    if md_table:
                        full_text_blocks.append(md_table)
        else:
            for para in doc.paragraphs:
                clean_para = _dp()._extract_docx_paragraph_text(
                    para,
                    style_fonts=style_fonts,
                    default_font=default_font,
                )
                if clean_para:
                    full_text_blocks.append(clean_para)
            for table in doc.tables:
                md_table = _dp()._extract_docx_table_markdown(
                    table,
                    style_fonts=style_fonts,
                    default_font=default_font,
                )
                if md_table:
                    full_text_blocks.append(md_table)

        # Đọc bổ sung SmartArt & Chú thích cuối trang / cuối tài liệu (Footnotes / Endnotes)
        smartart_blocks = extract_docx_smartart_blocks(file_bytes)
        if smartart_blocks:
            full_text_blocks.extend(smartart_blocks)

        note_state = {"used_legacy_font": False}
        raw_notes = extract_docx_footnotes_and_endnotes(
            file_bytes,
            decode_run_fn=lambda rt, fn: _dp()._decode_docx_run_text(rt, fn, state=note_state),
            style_fonts=style_fonts,
            default_font=default_font,
        )
        for rn in raw_notes:
            cleaned_n = _dp()._finalize_docx_paragraph_text(rn, used_legacy_font=note_state["used_legacy_font"])
            if cleaned_n:
                full_text_blocks.append(cleaned_n)

        # Cảnh báo rõ nếu có công thức MathType cũ / OLE (.wmf/.emf) không dịch được trên Linux
        mathtype_cnt = count_docx_unsupported_mathtype(file_bytes)
        if mathtype_cnt > 0:
            warn_msg = (
                f"Phát hiện {mathtype_cnt} công thức MathType đời cũ (.wmf/.emf) không thể tự dịch sang chữ; "
                "nên chuyển sang Word Equation chuẩn hoặc xuất sang PDF để OCR."
            )
            if warnings_out is not None and warn_msg not in warnings_out:
                warnings_out.append(warn_msg)
            if meta_out is not None:
                meta_out["unsupportedMathTypeCount"] = mathtype_cnt

        combined = "\n\n".join(full_text_blocks).strip()

        # Gom ảnh lớn trong Word để OCR khi: (1) Word toàn ảnh scan, HOẶC (2) Word hỗn hợp (rất ít chữ nhưng >= 2 ảnh trang lớn)
        rel_parts = getattr(getattr(doc, "part", None), "related_parts", None) or {}
        large_img_blobs: List[tuple] = []
        if isinstance(rel_parts, dict):
            for rp in rel_parts.values():
                ct = str(getattr(rp, "content_type", "") or "").lower()
                if not ct.startswith("image/"):
                    continue
                ext = ct.split("/", 1)[1].split(";")[0].strip()
                if ext in ("x-wmf", "x-emf", "wmf", "emf", "svg+xml") or not getattr(rp, "blob", None):
                    continue
                blob = rp.blob
                is_large = len(blob) >= 4 * 1024
                if is_large:
                    try:
                        from PIL import Image as _PilImg
                        with _PilImg.open(io.BytesIO(blob)) as _im:
                            _w, _h = _im.size
                            if _w < 180 or _h < 180 or (_w * _h) < 45_000:
                                is_large = False
                    except Exception:
                        pass
                if is_large:
                    large_img_blobs.append((blob, "jpg" if ext == "jpeg" else ext))

        need_docx_hybrid_ocr = (
            (not combined and len(large_img_blobs) >= 1)
            or (len(large_img_blobs) >= 2 and len(combined) < max(350, len(large_img_blobs) * 140))
        )
        if need_docx_hybrid_ocr and large_img_blobs:
            try:
                from .ocr_helper import ocr_image_blobs
            except ImportError:
                from ocr_helper import ocr_image_blobs
            eff_max_imgs = int(max_ocr_pages) if max_ocr_pages is not None and max_ocr_pages > 0 else 300
            ocr_blocks = ocr_image_blobs(
                large_img_blobs,
                _dp()._clean_ocr_text,
                scan_language=scan_language,
                max_images=eff_max_imgs,
                progress_cb=progress_cb,
                cancel_check=cancel_check,
                max_seconds=max_ocr_seconds,
            )
            if cancel_check and cancel_check():
                raise DocumentProcessingCancelled("Đã dừng xử lý theo yêu cầu người dùng")
            if ocr_blocks:
                full_text_blocks.extend(ocr_blocks)
                combined = "\n\n".join(full_text_blocks).strip()
                if meta_out is not None:
                    meta_out["docxOcrPages"] = len(ocr_blocks)

        if not combined:
            if mathtype_cnt > 0:
                raise ValueError(
                    f"Tệp Word chỉ chứa {mathtype_cnt} công thức ảnh MathType cũ (.wmf/.emf) và không có văn bản đọc được. "
                    "Vui lòng chuyển công thức sang Word Equation chuẩn hoặc xuất sang tệp PDF rồi tải lại."
                )
            raise ValueError("Tài liệu DOCX không chứa văn bản có thể trích xuất.")

        docx_images = extract_docx_embedded_images(
            doc=doc,
            extract_images_dir=extract_images_dir,
            document_id=document_id,
            filter_fn=_dp()._is_non_diagram_image,
            all_text=combined,
        )
        block_page_map: Dict[int, tuple] = {}
        pseudo_pages = _dp()._pack_blocks_into_pseudo_pages(
            full_text_blocks,
            block_page_map_out=block_page_map,
        )
        for p_item in pseudo_pages:
            p_item["images"] = []
        if docx_images and pseudo_pages:
            n_pages = len(pseudo_pages)
            max_blk_idx = max(0, len(full_text_blocks) - 1)
            for idx_im, im in enumerate(docx_images):
                sha16 = str(im.get("sha256") or "")
                b_idx = sha_to_block_idx.get(sha16)
                if b_idx is not None and block_page_map:
                    clamped_idx = min(max(0, b_idx), max_blk_idx)
                    target_p, pos_r = block_page_map.get(clamped_idx, (n_pages, 1.0))
                else:
                    target_p = min(n_pages, (idx_im * n_pages) // max(1, len(docx_images)) + 1)
                    pos_r = 0.0
                p_item = pseudo_pages[max(0, min(n_pages - 1, target_p - 1))]
                im["page"] = target_p
                im["page_number"] = target_p
                im["page_pos_ratio"] = pos_r
                p_item["images"].append(im)
        return pseudo_pages
