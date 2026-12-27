# -*- coding: utf-8 -*-
"""OMML-to-LaTeX maps & XML helpers for docx_semantic_helper."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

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

