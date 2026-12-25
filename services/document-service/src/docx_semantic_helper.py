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

_OMML_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

_UNICODE_MATH_TO_LATEX: Dict[str, str] = {
    "×": r"\times ",
    "÷": r"\div ",
    "±": r"\pm ",
    "∓": r"\mp ",
    "≤": r"\le ",
    "≥": r"\ge ",
    "≠": r"\ne ",
    "≈": r"\approx ",
    "≡": r"\equiv ",
    "∞": r"\infty ",
    "→": r"\to ",
    "⇒": r"\Rightarrow ",
    "⇔": r"\Leftrightarrow ",
    "←": r"\leftarrow ",
    "∈": r"\in ",
    "∉": r"\notin ",
    "⊂": r"\subset ",
    "⊆": r"\subseteq ",
    "∪": r"\cup ",
    "∩": r"\cap ",
    "∅": r"\emptyset ",
    "∀": r"\forall ",
    "∃": r"\exists ",
    "∂": r"\partial ",
    "∇": r"\nabla ",
    "∑": r"\sum ",
    "∏": r"\prod ",
    "∫": r"\int ",
    "∬": r"\iint ",
    "∮": r"\oint ",
    "√": r"\sqrt ",
    "α": r"\alpha ",
    "β": r"\beta ",
    "γ": r"\gamma ",
    "δ": r"\delta ",
    "ε": r"\varepsilon ",
    "θ": r"\theta ",
    "λ": r"\lambda ",
    "μ": r"\mu ",
    "π": r"\pi ",
    "ρ": r"\rho ",
    "σ": r"\sigma ",
    "τ": r"\tau ",
    "φ": r"\varphi ",
    "ω": r"\omega ",
    "Δ": r"\Delta ",
    "Σ": r"\Sigma ",
    "Ω": r"\Omega ",
    "Φ": r"\Phi ",
    "Ψ": r"\Psi ",
    "·": r"\cdot ",
    "°": r"^\circ ",
}

_NARY_CHAR_LATEX: Dict[str, str] = {
    "∑": r"\sum",
    "∏": r"\prod",
    "∫": r"\int",
    "∬": r"\iint",
    "∭": r"\iiint",
    "∮": r"\oint",
    "⋃": r"\bigcup",
    "⋂": r"\bigcap",
}

_ACCENT_CHAR_LATEX: Dict[str, str] = {
    "\u0304": r"\bar",
    "\u0302": r"\hat",
    "\u0303": r"\tilde",
    "\u20d7": r"\vec",
    "\u0307": r"\dot",
    "\u0308": r"\ddot",
    "¯": r"\bar",
    "^": r"\hat",
    "→": r"\vec",
    "~": r"\tilde",
}


def _local_tag(el: Any) -> str:
    tag = str(getattr(el, "tag", "") or "")
    return tag.split("}", 1)[1] if "}" in tag else tag


def _find_child(el: Any, local_name: str) -> Any:
    for child in el:
        if _local_tag(child) == local_name:
            return child
    return None


def _get_val_attr(el: Any, attr_local: str = "val") -> str:
    if el is None:
        return ""
    for k, v in getattr(el, "attrib", {}).items():
        lk = k.split("}", 1)[1] if "}" in k else k
        if lk == attr_local:
            return str(v or "")
    return ""


def _convert_math_text(raw: str) -> str:
    out = []
    for ch in raw:
        out.append(_UNICODE_MATH_TO_LATEX.get(ch, ch))
    return "".join(out)


def _omml_node_to_latex(node: Any) -> str:
    """Đệ quy chuyển một nút XML OMML sang biểu thức LaTeX sạch."""
    if node is None:
        return ""
    lname = _local_tag(node)

    if lname == "oMathPara":
        inner = " ".join(_omml_node_to_latex(ch) for ch in node if _local_tag(ch) == "oMath").strip()
        return inner

    if lname == "oMath":
        return "".join(_omml_node_to_latex(ch) for ch in node).strip()

    if lname == "t":
        return _convert_math_text(node.text or "")

    if lname == "r":
        parts = []
        for ch in node:
            ctag = _local_tag(ch)
            if ctag == "t":
                parts.append(_convert_math_text(ch.text or ""))
        return "".join(parts)

    if lname in ("e", "num", "den", "sub", "sup", "deg", "fName", "lim"):
        return "".join(_omml_node_to_latex(ch) for ch in node).strip()

    if lname == "f":
        f_pr = _find_child(node, "fPr")
        t_el = _find_child(f_pr, "type") if f_pr is not None else None
        num = _omml_node_to_latex(_find_child(node, "num"))
        den = _omml_node_to_latex(_find_child(node, "den"))
        if _get_val_attr(t_el) == "lin":
            return f"{num}/{den}"
        return f"\\frac{{{num}}}{{{den}}}"

    if lname == "sSup":
        base = _omml_node_to_latex(_find_child(node, "e"))
        sup = _omml_node_to_latex(_find_child(node, "sup"))
        return f"{{{base}}}^{{{sup}}}" if len(base) > 1 and not base.startswith("\\") else f"{base}^{{{sup}}}"

    if lname == "sSub":
        base = _omml_node_to_latex(_find_child(node, "e"))
        sub = _omml_node_to_latex(_find_child(node, "sub"))
        return f"{base}_{{{sub}}}"

    if lname == "sSubSup":
        base = _omml_node_to_latex(_find_child(node, "e"))
        sub = _omml_node_to_latex(_find_child(node, "sub"))
        sup = _omml_node_to_latex(_find_child(node, "sup"))
        return f"{base}_{{{sub}}}^{{{sup}}}"

    if lname == "rad":
        deg = _omml_node_to_latex(_find_child(node, "deg"))
        body = _omml_node_to_latex(_find_child(node, "e"))
        if deg:
            return f"\\sqrt[{deg}]{{{body}}}"
        return f"\\sqrt{{{body}}}"

    if lname == "nary":
        n_pr = _find_child(node, "naryPr")
        chr_el = _find_child(n_pr, "chr") if n_pr is not None else None
        op_char = _get_val_attr(chr_el) or "∫"
        op_latex = _NARY_CHAR_LATEX.get(op_char, r"\int")
        sub = _omml_node_to_latex(_find_child(node, "sub"))
        sup = _omml_node_to_latex(_find_child(node, "sup"))
        body = _omml_node_to_latex(_find_child(node, "e"))
        lim_part = op_latex
        if sub:
            lim_part += f"_{{{sub}}}"
        if sup:
            lim_part += f"^{{{sup}}}"
        return f"{lim_part} {body}".strip()

    if lname == "d":
        d_pr = _find_child(node, "dPr")
        beg = _get_val_attr(_find_child(d_pr, "begChr")) or "("
        end = _get_val_attr(_find_child(d_pr, "endChr")) or ")"
        sep = _get_val_attr(_find_child(d_pr, "sepChr")) or ","
        beg_l = "\\{" if beg == "{" else beg
        end_l = "\\}" if end == "}" else end
        elems = [_omml_node_to_latex(ch) for ch in node if _local_tag(ch) == "e"]
        return f"\\left{beg_l} {sep.join(elems)} \\right{end_l}"

    if lname == "m":
        rows = []
        for ch in node:
            if _local_tag(ch) == "mr":
                cells = [_omml_node_to_latex(e) for e in ch if _local_tag(e) == "e"]
                rows.append(" & ".join(cells))
        return "\\begin{pmatrix} " + " \\\\ ".join(rows) + " \\end{pmatrix}"

    if lname == "func":
        fn = _omml_node_to_latex(_find_child(node, "fName")).strip()
        arg = _omml_node_to_latex(_find_child(node, "e")).strip()
        if fn in ("sin", "cos", "tan", "cot", "log", "ln", "lim", "max", "min", "exp"):
            fn = f"\\{fn}"
        return f"{fn} {arg}".strip()

    if lname == "limLow":
        base = _omml_node_to_latex(_find_child(node, "e"))
        lim = _omml_node_to_latex(_find_child(node, "lim"))
        if base.strip() in ("lim", r"\lim"):
            return f"\\lim_{{{lim}}}"
        return f"{base}_{{{lim}}}"

    if lname == "limUpp":
        base = _omml_node_to_latex(_find_child(node, "e"))
        lim = _omml_node_to_latex(_find_child(node, "lim"))
        return f"{base}^{{{lim}}}"

    if lname in ("acc", "bar"):
        pr = _find_child(node, f"{lname}Pr")
        chr_el = _find_child(pr, "chr") if pr is not None else None
        cmd = _ACCENT_CHAR_LATEX.get(_get_val_attr(chr_el), r"\bar" if lname == "bar" else r"\hat")
        body = _omml_node_to_latex(_find_child(node, "e"))
        return f"{cmd}{{{body}}}"

    if lname in ("box", "groupChr", "eqArr", "borderBox"):
        return " ".join(_omml_node_to_latex(ch) for ch in node if _local_tag(ch) != f"{lname}Pr").strip()

    if lname in ("rPr", "ctrlPr", "fPr", "dPr", "naryPr", "radPr", "sSubPr", "sSupPr", "sSubSupPr", "mPr", "accPr", "barPr"):
        return ""

    return "".join(_omml_node_to_latex(ch) for ch in node)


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


def extract_docx_footnotes_and_endnotes(
    file_bytes: bytes,
    decode_run_fn: Callable[[str, str], str],
    style_fonts: Optional[Dict[str, str]] = None,
    default_font: str = "",
) -> List[str]:
    """Trích xuất nội dung Chú thích cuối trang (footnotes.xml) và cuối tài liệu (endnotes.xml) kèm giải mã font/OMML."""
    notes: List[str] = []
    if not file_bytes or not file_bytes.startswith(b"PK\x03\x04"):
        return notes
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            names = set(zf.namelist())
            for xml_name, tag_name, prefix in (
                ("word/footnotes.xml", "footnote", "[Chú thích]"),
                ("word/endnotes.xml", "endnote", "[Chú thích cuối]"),
            ):
                if xml_name not in names:
                    continue
                try:
                    root = ET.fromstring(zf.read(xml_name))
                except Exception:
                    continue
                for note_el in root:
                    if _local_tag(note_el) != tag_name:
                        continue
                    ntype = _get_val_attr(note_el, "type")
                    nid = _get_val_attr(note_el, "id")
                    if ntype in ("separator", "continuationSeparator") or nid in ("-1", "0"):
                        continue
                    note_paras = []
                    for child in note_el:
                        if _local_tag(child) == "p":
                            pt = _extract_xml_p_element_with_omml(
                                child,
                                decode_run_fn=decode_run_fn,
                                style_fonts=style_fonts,
                                default_font=default_font,
                            )
                            if pt:
                                note_paras.append(pt)
                    joined = " ".join(note_paras).strip()
                    if joined:
                        label = f"{prefix} ({nid})" if nid else prefix
                        notes.append(f"{label} {joined}")
    except Exception:
        return notes
    return notes


def extract_docx_smartart_blocks(file_bytes: bytes) -> List[str]:
    """Trích xuất văn bản bên trong sơ đồ SmartArt (`word/diagrams/data*.xml`)."""
    blocks: List[str] = []
    if not file_bytes or not file_bytes.startswith(b"PK\x03\x04"):
        return blocks
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            diag_files = sorted(
                n for n in zf.namelist() if n.lower().startswith("word/diagrams/data") and n.lower().endswith(".xml")
            )
            for df in diag_files[:20]:
                try:
                    root = ET.fromstring(zf.read(df))
                except Exception:
                    continue
                node_texts: List[str] = []
                seen = set()
                for pt in root.iter():
                    if _local_tag(pt) != "pt":
                        continue
                    if _get_val_attr(pt, "type") in ("pres", "parTrans", "sibTrans"):
                        continue
                    t_el = _find_child(pt, "t")
                    if t_el is None:
                        continue
                    texts = [
                        (el.text or "").strip()
                        for el in t_el.iter()
                        if _local_tag(el) == "t" and (el.text or "").strip()
                    ]
                    joined = re.sub(r"\s+", " ", " ".join(texts)).strip()
                    if joined and joined not in seen:
                        seen.add(joined)
                        node_texts.append(joined)
                if node_texts:
                    blocks.append("[Sơ đồ SmartArt] " + " • ".join(node_texts))
    except Exception:
        return blocks
    return blocks


def count_docx_unsupported_mathtype(file_bytes: bytes) -> int:
    """
    Đếm công thức MathType cũ / OLE nhúng dạng `.wmf`/`.emf` không thể tự chuyển sang văn bản/LaTeX.
    Dùng để cảnh báo minh bạch cho người dùng biết vùng công thức đó bị bỏ qua.
    """
    if not file_bytes or not file_bytes.startswith(b"PK\x03\x04"):
        return 0
    ole_eq_count = 0
    wmf_emf_count = 0
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            for info in zf.infolist():
                low = (info.filename or "").lower()
                if low.startswith("word/media/") and (low.endswith(".wmf") or low.endswith(".emf")):
                    if info.file_size >= 400:
                        wmf_emf_count += 1
            if "word/document.xml" in zf.namelist():
                doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
                ole_eq_count = len(re.findall(r'ProgID="Equation(?:\.[^"]*)?"', doc_xml, flags=re.IGNORECASE))
    except Exception:
        return 0
    if ole_eq_count > 0:
        return max(ole_eq_count, wmf_emf_count) if wmf_emf_count > 0 else ole_eq_count
    return wmf_emf_count


def extract_docx_embedded_images(
    doc: Any,
    extract_images_dir: Any,
    document_id: str,
    filter_fn: Callable[..., bool],
    all_text: str,
    max_images: int = 80,
) -> List[Dict[str, Any]]:
    """Tách ảnh minh họa thật trong word/media/ (bỏ icon nhỏ, lưu đĩa & tạo metadata ảnh cho RAG)."""
    if not extract_images_dir or doc is None:
        return []
    part = getattr(doc, "part", None)
    rel_parts = getattr(part, "related_parts", None)
    if not isinstance(rel_parts, dict):
        return []

    out_dir = Path(extract_images_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    seen_sha = set()
    captions = re.findall(
        r"(?:Hình|Sơ đồ|Biểu đồ|Đồ thị|Figure|Fig\.|Diagram|Chart)\s+[0-9A-Za-z\.\-]+[^\n\r]{0,90}",
        all_text or "",
        re.IGNORECASE,
    )

    for rel_part in rel_parts.values():
        if len(results) >= max_images:
            break
        ctype = str(getattr(rel_part, "content_type", "") or "").lower()
        if not ctype.startswith("image/"):
            continue
        ext = ctype.split("/", 1)[1].split(";")[0].strip()
        if ext in ("x-wmf", "x-emf", "wmf", "emf", "svg+xml"):
            continue
        if ext == "jpeg":
            ext = "jpg"
        blob = getattr(rel_part, "blob", None)
        if not blob or len(blob) < 1200:
            continue
        sha = hashlib.sha256(blob).hexdigest()[:16]
        if sha in seen_sha:
            continue

        w, h = 0, 0
        try:
            import io as _io
            from PIL import Image
            with Image.open(_io.BytesIO(blob)) as pil_im:
                w, h = pil_im.size
        except Exception:
            continue

        if filter_fn(img_bytes=blob, width=w, height=h, page_idx=1, total_pages=5, page_text=all_text):
            continue

        seen_sha.add(sha)
        img_idx = len(results) + 1
        fname = f"{document_id}_docx_img{img_idx}.{ext}"
        saved_path = out_dir / fname
        saved_path.write_bytes(blob)
        caption = (
            re.sub(r"\s+", " ", captions[img_idx - 1]).strip()[:120]
            if img_idx - 1 < len(captions)
            else f"Hình minh họa Word #{img_idx}"
        )
        results.append({
            "id": f"img-{document_id}-docx-{img_idx}",
            "url": f"/api/v1/documents/images/{fname}",
            "path": str(saved_path),
            "page": 1,
            "page_number": 1,
            "width": w,
            "height": h,
            "sha256": sha,
            "caption": caption,
        })

    return results
