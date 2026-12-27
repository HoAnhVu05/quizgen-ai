# -*- coding: utf-8 -*-
"""
DOCX Semantic Helper (Pure CPU, 0 token):
- Chuyển đổi công thức Word Equation OMML (<m:oMath>, <m:oMathPara>) sang LaTeX ($...$, $$...$$).
- Trích xuất văn bản trong TextBox / Shape (<w:txbxContent>) không để mất sơ đồ chữ trong Word.
- Trích xuất hình ảnh minh họa từ word/media/ (lọc icon/logo nhỏ, giữ hình học thuật kèm chú thích).
"""

from __future__ import annotations

import hashlib
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


try:
    from .docx_semantic_omml import (
        _ACCENT_CHAR_LATEX,
        _NARY_CHAR_LATEX,
        _OMML_NS,
        _UNICODE_MATH_TO_LATEX,
        _W_NS,
        _convert_math_text,
        _find_child,
        _get_val_attr,
        _local_tag,
        _omml_node_to_latex,
    )
    from .docx_semantic_media import (
        count_docx_unsupported_mathtype,
        extract_docx_embedded_images,
        extract_docx_footnotes_and_endnotes,
        extract_docx_smartart_blocks,
    )
except ImportError:
    from docx_semantic_omml import (
        _ACCENT_CHAR_LATEX,
        _NARY_CHAR_LATEX,
        _OMML_NS,
        _UNICODE_MATH_TO_LATEX,
        _W_NS,
        _convert_math_text,
        _find_child,
        _get_val_attr,
        _local_tag,
        _omml_node_to_latex,
    )
    from docx_semantic_media import (
        count_docx_unsupported_mathtype,
        extract_docx_embedded_images,
        extract_docx_footnotes_and_endnotes,
        extract_docx_smartart_blocks,
    )


def _extract_rfonts_name(r_fonts_el: Any) -> str:
    if r_fonts_el is None:
        return ""
    return (
        _get_val_attr(r_fonts_el, "ascii")
        or _get_val_attr(r_fonts_el, "hAnsi")
        or _get_val_attr(r_fonts_el, "cs")
        or ""
    )


def extract_docx_style_font_map(doc: Any) -> Tuple[Dict[str, str], str]:
    """
    Trích bảng ánh xạ style_id -> tên font (bao gồm kế thừa `basedOn` và `docDefaults`),
    giúp giải mã đúng font cũ (VNI-Times / .VnTime) được gắn ở Paragraph/Normal Style thay vì từng run.
    """
    style_fonts: Dict[str, str] = {}
    default_font = ""
    styles_obj = getattr(doc, "styles", None)
    styles_el = getattr(styles_obj, "element", None)
    if styles_el is None:
        return style_fonts, default_font

    doc_defs = _find_child(styles_el, "docDefaults")
    if doc_defs is not None:
        r_pr_def = _find_child(doc_defs, "rPrDefault")
        r_pr = _find_child(r_pr_def, "rPr") if r_pr_def is not None else None
        r_fonts = _find_child(r_pr, "rFonts") if r_pr is not None else None
        default_font = _extract_rfonts_name(r_fonts)

    based_on: Dict[str, str] = {}
    for st in styles_el:
        if _local_tag(st) != "style":
            continue
        st_id = _get_val_attr(st, "styleId")
        if not st_id:
            continue
        r_pr = _find_child(st, "rPr")
        r_fonts = _find_child(r_pr, "rFonts") if r_pr is not None else None
        fn = _extract_rfonts_name(r_fonts)
        if fn:
            style_fonts[st_id] = fn
        b_el = _find_child(st, "basedOn")
        b_val = _get_val_attr(b_el)
        if b_val:
            based_on[st_id] = b_val
        if not default_font and _get_val_attr(st, "default") in ("1", "true", "True") and fn:
            default_font = fn

    # Giải quyết chuỗi kế thừa tối đa 6 tầng
    for st_id in list(based_on.keys()):
        if st_id in style_fonts:
            continue
        cur = based_on.get(st_id)
        hops = 0
        while cur and hops < 6:
            if cur in style_fonts:
                style_fonts[st_id] = style_fonts[cur]
                break
            cur = based_on.get(cur)
            hops += 1

    if not default_font and "Normal" in style_fonts:
        default_font = style_fonts["Normal"]
    return style_fonts, default_font


_TXBX_BULLET_ONLY_RE = re.compile(r"^[•✓✔\-–\*▪◦○►➢➣❖]+$")
_TXBX_PUNCT_START_RE = re.compile(r"^[\)\]\},.;:!?]")
_TXBX_OP_BINARY_RE = re.compile(r"^(?:=|→|↔|±|≠|≤|≥|\+|>|<)$")
_TXBX_FORMULA_PREFIX_RE = re.compile(r"(?:[A-Za-z0-9\)\]Δ*])$")
_TXBX_CAPITALIZED_OR_NUM_RE = re.compile(r"^[0-9A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĂĐĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴỶỸΔΣ(]")


def _format_docx_textbox_blocks(textbox_lines: List[str]) -> str:
    """
    Gom các `<w:txbxContent>` trong cùng một `<w:p>` theo ngữ nghĩa:
    - Bullet đứng riêng (`•`, `✓`, `•` + text) xuống dòng gọn thay vì `• | Động hóa học`.
    - Các mảnh công thức/chỉ số hóa học bị PDF-to-DOCX chặt vụn (`C`, `4`, `H`, `9`, `Cl(`, `aq`, `)`) ghép liền mạch.
    - Chữ từng từ bị tách hộp (`Bài`, `tập`, `7`) ghép bằng dấu cách, chỉ giữ ` | ` giữa các nhãn sơ đồ độc lập nhiều từ.
    """
    cleaned = [t.strip() for t in textbox_lines if t and t.strip()]
    if not cleaned:
        return ""
    if len(cleaned) == 1:
        return cleaned[0]

    out_parts: List[str] = []
    for idx, tok in enumerate(cleaned):
        if idx == 0:
            out_parts.append(tok)
            continue
        prev = cleaned[idx - 1]
        if _TXBX_BULLET_ONLY_RE.match(prev):
            out_parts.append(" " + tok)
            continue
        if _TXBX_BULLET_ONLY_RE.match(tok):
            out_parts.append("\n" + tok)
            continue
        if prev.endswith(("(", "[", "{")):
            out_parts.append(tok)
            continue
        if _TXBX_PUNCT_START_RE.match(tok):
            out_parts.append(tok)
            continue
        if tok == "*" and len(prev) <= 3:
            out_parts.append(tok)
            continue
        if prev.endswith("*") and len(tok) <= 2 and tok.isalnum():
            out_parts.append(tok)
            continue
        if prev.endswith("-") and len(prev) >= 2 and re.match(r"^\d+[A-Za-z\)\]]*$", tok):
            out_parts.append(tok)
            continue
        if _TXBX_FORMULA_PREFIX_RE.search(prev) and len(prev) <= 4 and re.match(r"^\d+(?:[A-Za-z\(\)].*)?$", tok):
            out_parts.append(tok)
            continue
        if len(prev) <= 3 and prev[-1].isdigit() and re.match(r"^[A-Z][A-Za-z]?\(?$", tok):
            out_parts.append(tok)
            continue
        if _TXBX_OP_BINARY_RE.match(prev) or _TXBX_OP_BINARY_RE.match(tok):
            out_parts.append(" " + tok)
            continue
        if (
            len(prev.split()) >= 2
            and len(tok.split()) >= 2
            and _TXBX_CAPITALIZED_OR_NUM_RE.match(tok)
            and not prev.endswith((",", "-", "–", "(", "["))
        ):
            out_parts.append(" | " + tok)
            continue
        out_parts.append(" " + tok)

    return "".join(out_parts).strip()


def _extract_xml_p_element_with_omml(
    p_el: Any,
    decode_run_fn: Callable[[str, str], str],
    style_fonts: Optional[Dict[str, str]] = None,
    default_font: str = "",
) -> str:
    """
    Trích xuất 1 thẻ `<w:p>` (dùng chung cho body paragraph, khung TextBox `<w:txbxContent>` và Footnote/Endnote):
    - Kế thừa font từ `<w:rPr>` -> `<w:rStyle>` -> `<w:pStyle>` -> `default_font`
    - Dịch công thức OMML `<m:oMath>` / `<m:oMathPara>` sang LaTeX cả bên ngoài lẫn trong TextBox
    """
    if p_el is None:
        return ""

    s_map = style_fonts or {}
    p_pr = _find_child(p_el, "pPr")
    p_style_id = _get_val_attr(_find_child(p_pr, "pStyle")) if p_pr is not None else ""
    para_font = s_map.get(p_style_id, "") or default_font

    # Nếu `<w:pPr><w:rPr><w:rFonts>` đặt font riêng cho đoạn
    if p_pr is not None:
        p_rpr = _find_child(p_pr, "rPr")
        p_rfonts = _find_child(p_rpr, "rFonts") if p_rpr is not None else None
        pf = _extract_rfonts_name(p_rfonts)
        if pf:
            para_font = pf

    parts: List[str] = []
    textbox_lines: List[str] = []

    def _walk(node: Any) -> None:
        lname = _local_tag(node)
        if lname == "oMathPara":
            tex = re.sub(r"\s{2,}", " ", _omml_node_to_latex(node)).strip()
            if tex:
                parts.append(f" $${tex}$$ ")
            return
        if lname == "oMath":
            tex = re.sub(r"\s{2,}", " ", _omml_node_to_latex(node)).strip()
            if tex:
                parts.append(f"${tex}$")
            return
        if lname == "txbxContent":
            for t_p in node:
                if _local_tag(t_p) == "p":
                    t_txt = _extract_xml_p_element_with_omml(
                        t_p,
                        decode_run_fn=decode_run_fn,
                        style_fonts=s_map,
                        default_font=para_font,
                    )
                    if t_txt:
                        textbox_lines.append(t_txt)
            return
        if lname == "r":
            font_name = ""
            r_pr = _find_child(node, "rPr")
            if r_pr is not None:
                r_fonts = _find_child(r_pr, "rFonts")
                font_name = _extract_rfonts_name(r_fonts)
                if not font_name:
                    r_style_id = _get_val_attr(_find_child(r_pr, "rStyle"))
                    if r_style_id and r_style_id in s_map:
                        font_name = s_map[r_style_id]
            if not font_name:
                font_name = para_font

            txt_bits: List[str] = []
            for ch in node:
                ctag = _local_tag(ch)
                if ctag == "t":
                    txt_bits.append(ch.text or "")
                elif ctag == "tab":
                    txt_bits.append(" ")
                elif ctag == "br":
                    txt_bits.append("\n")
                elif ctag in ("drawing", "pict", "AlternateContent"):
                    # Chú ý: AlternateContent có cả mc:Choice và mc:Fallback dễ bị trùng TextBox; chỉ đọc node con drawing/pict trực tiếp hoặc Choice
                    _walk(ch)
            raw_r = "".join(txt_bits)
            if raw_r:
                parts.append(decode_run_fn(raw_r, font_name))
            return
        if lname == "AlternateContent":
            # Chỉ lấy `<mc:Choice>` để tránh đọc lặp nội dung TextBox trong `<mc:Fallback>`
            choice_el = _find_child(node, "Choice")
            target_el = choice_el if choice_el is not None else node
            for ch in target_el:
                _walk(ch)
            return
        for ch in node:
            _walk(ch)

    _walk(p_el)
    main_txt = "".join(parts).strip()

    # Nếu là mục liệt kê tự động (<w:numPr>) và chưa có tiền tố số/gạch đầu dòng -> thêm dấu • gọn
    if p_pr is not None and _find_child(p_pr, "numPr") is not None and main_txt:
        if not re.match(r"^(?:[•\-\*]|\d+[\.\)]|[a-zA-Z][\.\)]|Câu\s+\d+|Bài\s+\d+)", main_txt):
            main_txt = f"• {main_txt}"

    if textbox_lines:
        box_block = _format_docx_textbox_blocks(textbox_lines)
        main_txt = f"{main_txt}\n{box_block}".strip() if main_txt else box_block

    return main_txt


def extract_docx_paragraph_with_omml(
    para: Any,
    decode_run_fn: Callable[[str, str], str],
    style_fonts: Optional[Dict[str, str]] = None,
    default_font: str = "",
) -> str:
    """
    Trích xuất 1 đoạn văn Word theo đúng thứ tự XML: kết hợp text thường (qua decode_run_fn),
    công thức OMML (<m:oMath> -> $...$, <m:oMathPara> -> $$...$$), và nội dung TextBox (<w:txbxContent>).
    """
    el = getattr(para, "_element", None)
    return _extract_xml_p_element_with_omml(
        el,
        decode_run_fn=decode_run_fn,
        style_fonts=style_fonts,
        default_font=default_font,
    )

