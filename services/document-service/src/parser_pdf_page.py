# -*- coding: utf-8 -*-
"""Span-aware PDF page text/table/diagram extractor mixin."""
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

class _ParserPdfPageMixin:
    @classmethod
    def _extract_pdf_page_span_aware(
        cls,
        page: Any,
        font_collector: Optional[set] = None,
        semantic_out: Optional[Dict[str, Any]] = None,
    ) -> tuple:
        """
        Trích xuất từng trang PDF theo metadata font của từng span, tọa độ (y, x) và bảng Markdown cấu trúc.
        Trả về (clean_text, needs_forced_ocr).
        """
        try:
            try:
                import fitz as _fitz_flags_mod
                _dict_flags = getattr(_fitz_flags_mod, "TEXTFLAGS_TEXT", 195)
                page_dict = page.get_text("dict", flags=_dict_flags) or {}
            except TypeError:
                page_dict = page.get_text("dict") or {}
            page_width = float(page.rect.width or 595.0)
        except Exception:
            page_dict = {}
            page_width = 595.0

        extracted_tables = extract_pdf_tables_with_bboxes(page)
        table_bboxes = [t["bbox"] for t in extracted_tables]

        raw_spans: List[tuple] = []
        type3_char_count = 0
        raw_oi_cmap_hits = 0
        dense_page = False
        seen_vni_font = False
        seen_tcvn3_font = False

        for block in page_dict.get("blocks", []):
            if block.get("type", 0) != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    raw_s = span.get("text") or ""
                    if not raw_s.strip():
                        continue
                    sp_font = (span.get("font") or "").strip()
                    sp_font_l = sp_font.lower()
                    if "vni" in sp_font_l:
                        seen_vni_font = True
                    elif (
                        sp_font_l.startswith(".vn")
                        or "+.vn" in sp_font_l
                        or any(k in sp_font_l for k in ("vntime", "vnarial", "vnavant", "vnhelvet", "vnbahamas", "tcvn"))
                    ):
                        seen_tcvn3_font = True
                    if font_collector is not None and sp_font and not any(
                        k in sp_font_l for k in ("wingdings", "webdings", "symbol", "mt extra", "cmsy", "cmex", "euclid", "wp math")
                    ):
                        font_collector.add(sp_font)
                    bbox = span.get("bbox") or (0.0, 0.0, 0.0, 0.0)
                    x0, y0, x1, y1 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
                    if table_bboxes and is_bbox_inside_any((x0, y0, x1, y1), table_bboxes):
                        continue
                    font_size = float(span.get("size") or 0.0)
                    sp_h = max(y1 - y0, font_size, 8.0)
                    y_mid = (y0 + y1) / 2.0
                    decoded_txt, is_type3 = cls._decode_span_by_font(raw_s, sp_font)
                    decoded_chk = UniversalFontEngine.sanitize_control_chars(decoded_txt)
                    raw_oi_cmap_hits += sum(
                        1 for ch in decoded_chk
                        if ch in "\u01a2\u01a3\ufffd\u25a0\u25a1\u25ae\u25af" or ("\u0080" <= ch <= "\u009f")
                    )
                    if is_type3:
                        type3_char_count += len(decoded_txt.strip())
                    if decoded_txt.strip():
                        raw_spans.append((y_mid, y0, x0, x1, sp_h, decoded_txt))
                        if len(raw_spans) > 600:
                            dense_page = True
                            break
                if dense_page:
                    break
            if dense_page:
                break

        if dense_page:
            fallback_raw = ""
            try:
                fallback_raw = page.get_text("text") or ""
            except Exception:
                pass
            if fallback_raw:
                if seen_vni_font and not seen_tcvn3_font:
                    fallback_raw = UniversalFontEngine.convert_vni(fallback_raw, is_vni_font_span=True)
                elif seen_tcvn3_font and not seen_vni_font:
                    fallback_raw = UniversalFontEngine.convert_tcvn3_span(fallback_raw)
            joined = cls._clean_text(fallback_raw)
            if semantic_out is not None:
                semantic_out["page_dict"] = page_dict
                semantic_out["table_bboxes"] = table_bboxes
                semantic_out["selective_vision_needed"] = assess_page_selective_vision_need(
                    joined, page_dict, found_table_count=len(extracted_tables)
                )
            return joined, (raw_oi_cmap_hits >= 2 or cls._assess_needs_ocr(joined, type3_char_count=type3_char_count))

        if not raw_spans and not extracted_tables:
            fallback_raw = ""
            try:
                fallback_raw = page.get_text() or ""
            except Exception:
                pass
            cleaned_fb = cls._clean_text(fallback_raw)
            if semantic_out is not None:
                semantic_out["page_dict"] = page_dict
                semantic_out["table_bboxes"] = table_bboxes
                semantic_out["selective_vision_needed"] = False
            return cleaned_fb, (len(cleaned_fb.strip()) < 40 or cls._assess_needs_ocr(cleaned_fb))

        # Phát hiện bố cục 3 cột hoặc 2 cột thực sự theo rãnh dọc sạch (bảo toàn bảng biểu & thứ tự đọc)
        col1_spans = [sp for sp in raw_spans if sp[3] <= page_width * 0.34]
        col2_spans = [sp for sp in raw_spans if sp[2] >= page_width * 0.335 and sp[3] <= page_width * 0.665]
        col3_spans = [sp for sp in raw_spans if sp[2] >= page_width * 0.66]
        col3_crossing = [
            sp for sp in raw_spans
            if (sp[2] < page_width * 0.32 and sp[3] > page_width * 0.355)
            or (sp[2] < page_width * 0.645 and sp[3] > page_width * 0.68)
        ]
        is_three_column = False
        if (
            len(col1_spans) >= 6
            and len(col2_spans) >= 6
            and len(col3_spans) >= 6
            and len(col3_crossing) <= max(2, len(raw_spans) // 20)
        ):
            y_buckets_3: Dict[int, List[tuple]] = {}
            for sp in raw_spans:
                yk = int(round(sp[0] / 4.0))
                y_buckets_3.setdefault(yk, []).append(sp)
            three_rows = 0
            bridge_3 = 0
            for row_sps in y_buckets_3.values():
                has_bridge = any(
                    (sp[2] < page_width * 0.32 and sp[3] > page_width * 0.355)
                    or (sp[2] < page_width * 0.645 and sp[3] > page_width * 0.68)
                    for sp in row_sps
                )
                if has_bridge:
                    bridge_3 += 1
                    continue
                c_hits = (
                    int(any(sp[3] <= page_width * 0.34 for sp in row_sps))
                    + int(any(sp[2] >= page_width * 0.335 and sp[3] <= page_width * 0.665 for sp in row_sps))
                    + int(any(sp[2] >= page_width * 0.66 for sp in row_sps))
                )
                if c_hits >= 2:
                    three_rows += 1
            is_three_column = three_rows >= 5 and bridge_3 <= max(2, three_rows // 4)

        left_spans = [sp for sp in raw_spans if sp[3] <= page_width * 0.49]
        right_spans = [sp for sp in raw_spans if sp[2] >= page_width * 0.51]
        crossing_spans = [sp for sp in raw_spans if sp[2] < page_width * 0.485 and sp[3] > page_width * 0.515]
        is_two_column = False
        if (
            not is_three_column
            and len(left_spans) >= 8
            and len(right_spans) >= 8
            and len(crossing_spans) <= max(2, len(raw_spans) // 20)
        ):
            wide_gutter_rows = 0
            center_bridge_rows = 0
            y_buckets: Dict[int, List[tuple]] = {}
            for sp in raw_spans:
                yk = int(round(sp[0] / 4.0))
                y_buckets.setdefault(yk, []).append(sp)
            band_l = page_width * 0.485
            band_r = page_width * 0.515
            for row_sps in y_buckets.values():
                has_center_span = any(sp[3] > band_l and sp[2] < band_r for sp in row_sps)
                if has_center_span:
                    center_bridge_rows += 1
                    continue
                l_row = [sp for sp in row_sps if sp[3] <= band_l]
                r_row = [sp for sp in row_sps if sp[2] >= band_r]
                if l_row and r_row:
                    wide_gutter_rows += 1
            is_two_column = wide_gutter_rows >= 6 and center_bridge_rows <= max(2, wide_gutter_rows // 4)

        if extracted_tables and not is_two_column and not is_three_column:
            # Đan xen văn bản và bảng Markdown đúng theo tọa độ dọc trên trang
            bands: List[List[tuple]] = [[] for _ in range(len(extracted_tables) + 1)]
            for sp in raw_spans:
                band_idx = sum(1 for tbl in extracted_tables if tbl["y_mid"] <= sp[0])
                bands[band_idx].append(sp)
            chunks_joined: List[str] = []
            for idx_b, tbl in enumerate(extracted_tables):
                seg_lines = cls._cluster_spans_into_lines(bands[idx_b])
                seg_txt = cls._normalize_pdf_text_segment("\n".join(seg_lines))
                if seg_txt:
                    chunks_joined.append(seg_txt)
                chunks_joined.append(tbl["markdown"])
            tail_lines = cls._cluster_spans_into_lines(bands[len(extracted_tables)])
            tail_txt = cls._normalize_pdf_text_segment("\n".join(tail_lines))
            if tail_txt:
                chunks_joined.append(tail_txt)
            joined = "\n\n".join(chunks_joined).strip()
        elif is_three_column:
            three_set = set(map(id, col1_spans + col2_spans + col3_spans))
            other_spans = [sp for sp in raw_spans if id(sp) not in three_set]
            lines = (
                cls._cluster_spans_into_lines(col1_spans)
                + cls._cluster_spans_into_lines(col2_spans)
                + cls._cluster_spans_into_lines(col3_spans)
                + cls._cluster_spans_into_lines(other_spans)
            )
            joined = cls._normalize_pdf_text_segment("\n".join(lines))
            if extracted_tables:
                joined = (joined + "\n\n" + "\n\n".join(t["markdown"] for t in extracted_tables)).strip()
        elif is_two_column:
            other_spans = [sp for sp in raw_spans if sp not in left_spans and sp not in right_spans]
            lines = (
                cls._cluster_spans_into_lines(left_spans)
                + cls._cluster_spans_into_lines(right_spans)
                + cls._cluster_spans_into_lines(other_spans)
            )
            joined = cls._normalize_pdf_text_segment("\n".join(lines))
            if extracted_tables:
                joined = (joined + "\n\n" + "\n\n".join(t["markdown"] for t in extracted_tables)).strip()
        else:
            lines = cls._cluster_spans_into_lines(raw_spans)
            joined = cls._normalize_pdf_text_segment("\n".join(lines))

        if semantic_out is not None:
            semantic_out["page_dict"] = page_dict
            semantic_out["table_bboxes"] = table_bboxes
            semantic_out["selective_vision_needed"] = assess_page_selective_vision_need(
                joined, page_dict, found_table_count=len(extracted_tables)
            )

        return joined, (raw_oi_cmap_hits >= 2 or cls._assess_needs_ocr(joined, type3_char_count=type3_char_count))
