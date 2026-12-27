# -*- coding: utf-8 -*-
"""DOCX run, paragraph, table, and pseudo-page packing helpers mixin."""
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

def _dp():
    from .parser import DocumentParser
    return DocumentParser

class _ParserDocxHelpersMixin:
    @staticmethod
    def _decode_docx_run_text(rtxt: str, font_name: str, state: Optional[Dict[str, bool]] = None) -> str:
        """Giải mã 1 run Word theo đúng font khai báo (.VnTime / VNI / Symbol) hoặc tự phát hiện VNI/TCVN3 nếu thiếu rFonts."""
        fn_l = (font_name or "").strip().lower()
        is_explicit_legacy_or_symbol = bool(
            fn_l
            and (
                "vni" in fn_l
                or fn_l.startswith(".vn")
                or "+.vn" in fn_l
                or any(
                    k in fn_l
                    for k in (
                        "vntime", "vnarial", "vnavant", "vnhelvet", "vnbahamas", "tcvn",
                        "wingdings", "webdings", "symbol", "mt extra", "cmsy", "cmex", "euclid", "wp math",
                    )
                )
            )
        )
        if is_explicit_legacy_or_symbol:
            if state is not None:
                state["used_legacy_font"] = True
            decoded, _ = _dp()._decode_span_by_font(rtxt, font_name)
            return decoded
        if not fn_l and (UniversalFontEngine.is_tcvn3(rtxt) or UniversalFontEngine.is_vni(rtxt)):
            if state is not None:
                state["used_legacy_font"] = True
            if UniversalFontEngine.is_vni(rtxt):
                return UniversalFontEngine.convert_vni(rtxt)
            return UniversalFontEngine.convert_tcvn3(rtxt)
        return (
            UniversalFontEngine.clean_pdf_ligatures(rtxt)
            .replace("\u01a2", "Ư")
            .replace("\u01a3", "ư")
        )

    @staticmethod
    def _finalize_docx_paragraph_text(raw_joined: str, used_legacy_font: bool = False) -> str:
        if not raw_joined:
            return ""
        prose_only = re.sub(r"\$\$?[^\$]+\$\$?", " ", raw_joined)
        is_clean_docx_uni = (
            not used_legacy_font
            and not UniversalFontEngine.is_vni(prose_only)
            and not UniversalFontEngine.is_tcvn3(prose_only)
            and not UniversalFontEngine.is_viqr(prose_only)
        )
        return _dp()._clean_text(raw_joined, skip_heuristic_repair=is_clean_docx_uni)

    @staticmethod
    def _extract_docx_paragraph_text(
        para: Any,
        style_fonts: Optional[Dict[str, str]] = None,
        default_font: str = "",
    ) -> str:
        """Giải mã từng run (kể cả kế thừa font từ Style) + công thức OMML (<m:oMath>) + TextBox (<w:txbxContent>)."""
        state = {"used_legacy_font": False}

        def _decode_fn(rtxt: str, font_name: str) -> str:
            return _dp()._decode_docx_run_text(rtxt, font_name, state=state)

        el = getattr(para, "_element", None)
        if el is not None:
            raw_joined = extract_docx_paragraph_with_omml(
                para,
                _decode_fn,
                style_fonts=style_fonts,
                default_font=default_font,
            )
        else:
            runs = getattr(para, "runs", None) or []
            if not runs:
                raw_p = getattr(para, "text", "") or ""
                is_clean_uni = not (
                    UniversalFontEngine.is_vni(raw_p)
                    or UniversalFontEngine.is_tcvn3(raw_p)
                    or UniversalFontEngine.is_viqr(raw_p)
                )
                return _dp()._clean_text(raw_p, skip_heuristic_repair=is_clean_uni)
            parts: List[str] = []
            p_style_font = ""
            try:
                if getattr(para, "style", None) and getattr(para.style, "font", None) and para.style.font.name:
                    p_style_font = str(para.style.font.name)
            except Exception:
                p_style_font = ""
            for run in runs:
                rtxt = getattr(run, "text", "") or ""
                if not rtxt:
                    continue
                font_name = ""
                try:
                    if getattr(run, "font", None) and run.font.name:
                        font_name = str(run.font.name)
                except Exception:
                    font_name = ""
                parts.append(_decode_fn(rtxt, font_name or p_style_font or default_font))
            raw_joined = "".join(parts)

        return _dp()._finalize_docx_paragraph_text(raw_joined, used_legacy_font=state["used_legacy_font"])

    @staticmethod
    def _extract_docx_xml_tbl_inline(
        tbl_el: Any,
        style_fonts: Optional[Dict[str, str]] = None,
        default_font: str = "",
        depth: int = 0,
    ) -> str:
        """Đọc đệ quy bảng lồng bên trong ô bảng Word (<w:tbl> bên trong <w:tc>)."""
        if tbl_el is None or depth > 3:
            return ""
        try:
            from .docx_semantic_helper import _extract_xml_p_element_with_omml, _local_tag
        except ImportError:
            from docx_semantic_helper import _extract_xml_p_element_with_omml, _local_tag

        rows_txt: List[str] = []
        for row_el in tbl_el:
            if _local_tag(row_el) != "tr":
                continue
            cell_vals: List[str] = []
            for tc_el in row_el:
                if _local_tag(tc_el) != "tc":
                    continue
                parts: List[str] = []
                for child in tc_el:
                    ctag = _local_tag(child)
                    if ctag == "p":
                        st = {"used_legacy_font": False}
                        raw_p = _extract_xml_p_element_with_omml(
                            child,
                            lambda rt, fn, _s=st: _dp()._decode_docx_run_text(rt, fn, state=_s),
                            style_fonts=style_fonts,
                            default_font=default_font,
                        )
                        txt_p = _dp()._finalize_docx_paragraph_text(raw_p, st["used_legacy_font"])
                        if txt_p:
                            parts.append(txt_p)
                    elif ctag == "tbl":
                        nested = _dp()._extract_docx_xml_tbl_inline(
                            child,
                            style_fonts=style_fonts,
                            default_font=default_font,
                            depth=depth + 1,
                        )
                        if nested:
                            parts.append(f"[{nested}]")
                joined_c = " ".join(parts).strip()
                if joined_c:
                    cell_vals.append(joined_c)
            if cell_vals:
                rows_txt.append(" | ".join(cell_vals))
        return " ; ".join(rows_txt)

    @staticmethod
    def _extract_docx_table_markdown(
        table: Any,
        style_fonts: Optional[Dict[str, str]] = None,
        default_font: str = "",
    ) -> str:
        try:
            from .docx_semantic_helper import _extract_xml_p_element_with_omml, _local_tag
        except ImportError:
            from docx_semantic_helper import _extract_xml_p_element_with_omml, _local_tag

        table_rows: List[str] = []
        is_first_row = True
        col_count = 0
        for row in table.rows:
            seen_tc = set()
            row_cells = []
            for cell in row.cells:
                if cell._tc not in seen_tc:
                    seen_tc.add(cell._tc)
                    cell_parts: List[str] = []
                    tc_children = list(cell._tc) if getattr(cell, "_tc", None) is not None else []
                    has_nested_tbl = any(_local_tag(ch) == "tbl" for ch in tc_children)
                    if has_nested_tbl:
                        for ch in tc_children:
                            ctag = _local_tag(ch)
                            if ctag == "p":
                                st = {"used_legacy_font": False}
                                raw_p = _extract_xml_p_element_with_omml(
                                    ch,
                                    lambda rt, fn, _s=st: _dp()._decode_docx_run_text(rt, fn, state=_s),
                                    style_fonts=style_fonts,
                                    default_font=default_font,
                                )
                                txt_p = _dp()._finalize_docx_paragraph_text(raw_p, st["used_legacy_font"])
                                if txt_p:
                                    cell_parts.append(txt_p)
                            elif ctag == "tbl":
                                nested = _dp()._extract_docx_xml_tbl_inline(
                                    ch,
                                    style_fonts=style_fonts,
                                    default_font=default_font,
                                    depth=1,
                                )
                                if nested:
                                    cell_parts.append(f"(Bảng con: {nested})")
                    else:
                        cell_parts = [
                            _dp()._extract_docx_paragraph_text(p, style_fonts=style_fonts, default_font=default_font)
                            for p in cell.paragraphs
                        ]
                    cell_raw = " ".join(p for p in cell_parts if p) or _dp()._clean_text(cell.text)
                    cell_clean = re.sub(r"\s+", " ", cell_raw.replace("\n", " ")).strip()
                    cell_clean = cell_clean.replace("|", "&#124;")
                    row_cells.append(cell_clean if cell_clean else "-")
            if row_cells:
                if is_first_row:
                    col_count = len(row_cells)
                    table_rows.append("| " + " | ".join(row_cells) + " |")
                    table_rows.append("| " + " | ".join(["---"] * col_count) + " |")
                    is_first_row = False
                else:
                    while len(row_cells) < col_count:
                        row_cells.append("-")
                    table_rows.append("| " + " | ".join(row_cells[:col_count]) + " |")
        return "\n".join(table_rows)

    @staticmethod
    def _pack_blocks_into_pseudo_pages(
        blocks: List[str],
        target_words: int = 400,
        block_page_map_out: Optional[Dict[int, tuple]] = None,
    ) -> List[Dict[str, Any]]:
        """Đóng gói danh sách đoạn văn/bảng thành các trang giả lập (~400 từ/trang) mà không cắt gãy cấu trúc."""
        pseudo_pages: List[Dict[str, Any]] = []
        current_blocks: List[str] = []
        current_indices: List[int] = []
        current_words = 0

        def _flush_page() -> None:
            if not current_blocks:
                return
            p_num = len(pseudo_pages) + 1
            pseudo_pages.append({
                "page_number": p_num,
                "text": "\n\n".join(current_blocks),
            })
            if block_page_map_out is not None and current_indices:
                span = max(1, len(current_indices) - 1)
                for pos_i, orig_idx in enumerate(current_indices):
                    block_page_map_out[orig_idx] = (p_num, round(pos_i / span, 3))

        for b_idx, block in enumerate(blocks):
            b_words = len(block.split())
            if current_blocks and (current_words + b_words) > target_words and current_words >= 150:
                _flush_page()
                current_blocks = [block]
                current_indices = [b_idx]
                current_words = b_words
            else:
                current_blocks.append(block)
                current_indices.append(b_idx)
                current_words += b_words

        _flush_page()
        return pseudo_pages
