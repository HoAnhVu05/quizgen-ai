# -*- coding: utf-8 -*-
"""DocumentParser facade composing font, PDF, and DOCX mixins."""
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
import sys as _sys
from . import parser_pdf as _parser_pdf
from .parser_docx import _ParserDocxMixin
from .parser_docx_helpers import _ParserDocxHelpersMixin
from .parser_fonts_lines import DocumentProcessingCancelled, _ParserFontsLinesMixin
from .parser_pdf import _ParserPdfMixin
from .parser_pdf_page import _ParserPdfPageMixin
_parser_pdf._PARSER_FACADE_MOD = _sys.modules[__name__]


class DocumentParser(_ParserFontsLinesMixin, _ParserPdfPageMixin, _ParserPdfMixin, _ParserDocxHelpersMixin, _ParserDocxMixin):
    """Bộ bóc tách tài liệu học thuật đa định dạng (PDF/DOCX/TXT)."""
    pass
