import re
from typing import List, Tuple, Optional
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls
from .blueprint_helpers import repair_latex_control_chars, clean_latex_to_text, _LATEX_SYMBOLS_MAP


MATH_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

_COMMAND_UNICODE = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
    "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "θ",
    "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν",
    "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ",
    "upsilon": "υ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    "times": "×", "cdot": "·", "div": "÷", "pm": "±", "mp": "∓",
    "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "ne": "≠",
    "approx": "≈", "equiv": "≡", "infty": "∞", "partial": "∂", "nabla": "∇",
    "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆", "supset": "⊃", "supseteq": "⊇",
    "cup": "∪", "cap": "∩", "emptyset": "∅", "setminus": "∖",
    "forall": "∀", "exists": "∃", "neg": "¬", "lnot": "¬",
    "land": "∧", "wedge": "∧", "lor": "∨", "vee": "∨",
    "to": "→", "rightarrow": "→", "leftarrow": "←", "leftrightarrow": "↔",
    "Rightarrow": "⇒", "implies": "⇒", "iff": "⇔", "mapsto": "↦", "propto": "∝",
    "circ": "°", "degree": "°", "angle": "∠", "perp": "⊥", "parallel": "∥",
    "triangle": "△", "cong": "≅", "prime": "′", "dots": "…", "ldots": "…", "cdots": "⋯",
    "sum": "∑", "int": "∫", "iint": "∬", "iiint": "∭", "oint": "∮", "prod": "∏",
    "sin": "sin", "cos": "cos", "tan": "tan", "cot": "cot", "sec": "sec", "csc": "csc",
    "arcsin": "arcsin", "arccos": "arccos", "arctan": "arctan",
    "sinh": "sinh", "cosh": "cosh", "tanh": "tanh",
    "log": "log", "ln": "ln", "lg": "lg", "exp": "exp", "lim": "lim",
    "max": "max", "min": "min", "det": "det",
    "%": "%", "&": "&", "_": "_", "#": "#", "{": "{", "}": "}",
}

_GREEK_OR_OP_FUNCS = {"sin", "cos", "tan", "cot", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "log", "ln", "lg", "exp", "lim", "max", "min", "det"}


_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_DELIM_ESCAPED_MAP = {
    "{": "{", "}": "}", "|": "‖", "Vert": "‖", "vert": "|",
    "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋",
    "lceil": "⌈", "rceil": "⌉", "backslash": "\\", ".": "",
}
_ACCENT_MAP = {"vec": "\u20d7", "hat": "\u0302", "bar": "\u0304", "tilde": "\u0303"}


def _xml_escape(text: str) -> str:
    cleaned = _XML_CTRL_RE.sub("", text)
    return (
        cleaned.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def _omml_run(text: str, normal_text: bool = False) -> str:
    if not text:
        return ""
    rpr = "<m:rPr><m:nor/></m:rPr>" if normal_text else '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>'
    return f"<m:r>{rpr}<m:t xml:space=\"preserve\">{_xml_escape(text)}</m:t></m:r>"


class _LatexOmmlParser:
    """Bộ phân tích LaTeX gọn nhẹ sang XML Word OMML (m:oMath)."""

    def __init__(self, src: str):
        self.src = src.strip()
        self.pos = 0
        self.length = len(self.src)

    def _skip_ws(self):
        while self.pos < self.length and self.src[self.pos].isspace():
            self.pos += 1

    def parse_group_or_atom(self) -> str:
        self._skip_ws()
        if self.pos >= self.length:
            return _omml_run("")
        ch = self.src[self.pos]
        if ch == "{":
            self.pos += 1
            inner = self.parse_sequence(stop_chars={"}"})
            if self.pos < self.length and self.src[self.pos] == "}":
                self.pos += 1
            return inner
        if ch == "\\":
            return self._parse_command(allow_scripts=False)
        self.pos += 1
        return _omml_run(ch)

    def _read_command_name(self) -> str:
        self.pos += 1  # skip '\'
        if self.pos >= self.length:
            return ""
        if not self.src[self.pos].isalpha():
            ch = self.src[self.pos]
            self.pos += 1
            return ch
        start = self.pos
        while self.pos < self.length and self.src[self.pos].isalpha():
            self.pos += 1
        return self.src[start:self.pos]

    def _read_braced_raw(self) -> str:
        self._skip_ws()
        if self.pos >= self.length:
            return ""
        if self.src[self.pos] != "{":
            c = self.src[self.pos]
            self.pos += 1
            return c
        self.pos += 1
        depth = 1
        out: List[str] = []
        while self.pos < self.length and depth > 0:
            c = self.src[self.pos]
            self.pos += 1
            if c == "{":
                depth += 1
                out.append(c)
            elif c == "}":
                depth -= 1
                if depth > 0:
                    out.append(c)
            else:
                out.append(c)
        return "".join(out)

    def _read_bracket_raw(self) -> Optional[str]:
        self._skip_ws()
        if self.pos >= self.length or self.src[self.pos] != "[":
            return None
        self.pos += 1
        depth = 1
        out: List[str] = []
        while self.pos < self.length and depth > 0:
            c = self.src[self.pos]
            self.pos += 1
            if c == "[":
                depth += 1
                out.append(c)
            elif c == "]":
                depth -= 1
                if depth > 0:
                    out.append(c)
            else:
                out.append(c)
        return "".join(out)

    def _is_right_cmd(self) -> bool:
        return (
            self.src.startswith("\\right", self.pos)
            and (self.pos + 6 >= self.length or not self.src[self.pos + 6].isalpha())
        )

    def _read_delimiter(self, default: str) -> str:
        self._skip_ws()
        if self.pos >= self.length:
            return default
        if self.src[self.pos] == "\\":
            cmd = self._read_command_name()
            if cmd in _DELIM_ESCAPED_MAP:
                return _DELIM_ESCAPED_MAP[cmd]
            return _COMMAND_UNICODE.get(cmd, cmd)
        ch = self.src[self.pos]
        self.pos += 1
        return "" if ch == "." else ch

    def _parse_command(self, allow_scripts: bool = True) -> str:
        cmd = self._read_command_name()
        if cmd in ("frac", "dfrac", "tfrac"):
            num = self.parse_group_or_atom()
            den = self.parse_group_or_atom()
            return f"<m:f><m:num>{num}</m:num><m:den>{den}</m:den></m:f>"
        if cmd == "sqrt":
            deg_raw = self._read_bracket_raw()
            body = self.parse_group_or_atom()
            if deg_raw is not None:
                deg_omml = _LatexOmmlParser(deg_raw).parse_sequence()
                return f"<m:rad><m:deg>{deg_omml}</m:deg><m:e>{body}</m:e></m:rad>"
            return f'<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>{body}</m:e></m:rad>'
        if cmd in ("text", "textrm", "textsf", "textbf", "textit", "texttt", "mathrm", "operatorname"):
            raw_t = self._read_braced_raw()
            return _omml_run(raw_t, normal_text=True)
        if cmd == "overline":
            body = self.parse_group_or_atom()
            return f'<m:bar><m:barPr><m:pos m:val="top"/></m:barPr><m:e>{body}</m:e></m:bar>'
        if cmd == "underline":
            body = self.parse_group_or_atom()
            return f'<m:bar><m:barPr><m:pos m:val="bot"/></m:barPr><m:e>{body}</m:e></m:bar>'
        if cmd in _ACCENT_MAP:
            body = self.parse_group_or_atom()
            return f'<m:acc><m:accPr><m:chr m:val="{_ACCENT_MAP[cmd]}"/></m:accPr><m:e>{body}</m:e></m:acc>'
        if cmd in ("mathbf", "mathit", "mathbb", "mathcal", "mathsf", "emph"):
            if cmd == "mathbb":
                raw_t = self._read_braced_raw()
                bb_map = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ"}
                return _omml_run(bb_map.get(raw_t.strip(), raw_t))
            return self.parse_group_or_atom()
        if cmd == "left":
            beg = self._read_delimiter("(")
            inner, end_chr = self.parse_until_right()
            return (
                f'<m:d><m:dPr><m:begChr m:val="{_xml_escape(beg)}"/><m:endChr m:val="{_xml_escape(end_chr)}"/></m:dPr>'
                f"<m:e>{inner}</m:e></m:d>"
            )
        if cmd in ("quad", "qquad"):
            return _omml_run("   " if cmd == "quad" else "     ")
        if cmd in (",", ";", ":", "!"):
            return _omml_run(" ")
        if cmd in _COMMAND_UNICODE:
            sym = _COMMAND_UNICODE[cmd]
            return _omml_run(sym, normal_text=(cmd in _GREEK_OR_OP_FUNCS))
        return _omml_run(cmd)

    def parse_until_right(self) -> Tuple[str, str]:
        chunks: List[str] = []
        end_delim = ")"
        while self.pos < self.length:
            if self._is_right_cmd():
                self.pos += 6
                end_delim = self._read_delimiter(")")
                break
            chunk = self._parse_atom_with_scripts()
            if chunk:
                chunks.append(chunk)
        return ("".join(chunks), end_delim)

    def _parse_atom_with_scripts(self) -> str:
        self._skip_ws()
        if self.pos >= self.length:
            return ""
        ch = self.src[self.pos]
        if ch == "{":
            self.pos += 1
            base = self.parse_sequence(stop_chars={"}"})
            if self.pos < self.length and self.src[self.pos] == "}":
                self.pos += 1
        elif ch == "\\":
            if self._is_right_cmd():
                return ""
            base = self._parse_command(allow_scripts=True)
        else:
            # Gom chữ/số liên tiếp miễn không vướng ^ hoặc _ kế tiếp
            if ch.isalnum() or ch in "+-=*/.,()<>|":
                start = self.pos
                self.pos += 1
                while (
                    self.pos < self.length
                    and (self.src[self.pos].isalnum() or self.src[self.pos] in "+-=*/.,<>|")
                ):
                    nxt = self.src[self.pos + 1] if self.pos + 1 < self.length else ""
                    if nxt in ("^", "_"):
                        # Dừng trước ký tự có gắn mũ/chỉ số dưới để mũ gắn đúng vào 1 ký tự
                        if self.pos > start:
                            break
                    self.pos += 1
                base = _omml_run(self.src[start:self.pos])
            else:
                self.pos += 1
                base = _omml_run(ch)

        sub_omml: Optional[str] = None
        sup_omml: Optional[str] = None
        while True:
            self._skip_ws()
            if self.pos < self.length and self.src[self.pos] == "_" and sub_omml is None:
                self.pos += 1
                sub_omml = self.parse_group_or_atom()
            elif self.pos < self.length and self.src[self.pos] == "^" and sup_omml is None:
                self.pos += 1
                sup_omml = self.parse_group_or_atom()
            else:
                break

        if sub_omml is not None and sup_omml is not None:
            return f"<m:sSubSup><m:e>{base}</m:e><m:sub>{sub_omml}</m:sub><m:sup>{sup_omml}</m:sup></m:sSubSup>"
        if sup_omml is not None:
            return f"<m:sSup><m:e>{base}</m:e><m:sup>{sup_omml}</m:sup></m:sSup>"
        if sub_omml is not None:
            return f"<m:sSub><m:e>{base}</m:e><m:sub>{sub_omml}</m:sub></m:sSub>"
        return base

    def parse_sequence(self, stop_chars: Optional[set] = None) -> str:
        chunks: List[str] = []
        while self.pos < self.length:
            self._skip_ws()
            if self.pos >= self.length:
                break
            if stop_chars and self.src[self.pos] in stop_chars:
                break
            if self._is_right_cmd():
                break
            prev_pos = self.pos
            chunk = self._parse_atom_with_scripts()
            if chunk:
                chunks.append(chunk)
            if self.pos == prev_pos:
                self.pos += 1
        return "".join(chunks)


def latex_to_omml_element(latex_expr: str):
    """Tạo đối tượng XML <m:oMath> chuẩn Word từ chuỗi LaTeX; trả về None nếu cần fallback văn bản."""
    cleaned = repair_latex_control_chars(latex_expr or "").strip()
    if not cleaned:
        return None
    # Không chuyển đổi các môi trường Ma trận phức tạp (\begin{cases}, \begin{array}...) — fallback Unicode
    if "\\begin{" in cleaned:
        return None
    try:
        inner_xml = _LatexOmmlParser(cleaned).parse_sequence()
        if not inner_xml.strip():
            return None
        omath_xml = (
            f'<m:oMath xmlns:m="{MATH_NS}" xmlns:w="{WORD_NS}">'
            f"{inner_xml}"
            f"</m:oMath>"
        )
        return parse_xml(omath_xml)
    except Exception:
        return None


_MATH_SPLIT_RE = re.compile(
    r"(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|(?<!\\)\$[^\n$]+?(?<!\\)\$)"
)


def add_formatted_math_runs(
    paragraph,
    text: str,
    bold: bool = False,
    italic: bool = False,
    font_size_pt: Optional[float] = None,
    color_rgb=None,
) -> None:
    """
    Chèn văn bản vào Word paragraph: các đoạn $...$ / $$...$$ được dựng thành Equation Word thật (m:oMath),
    văn bản xung quanh giữ nguyên định dạng font/kích thước/màu sắc.
    """
    from docx.shared import Pt

    raw = repair_latex_control_chars(text or "")
    if not raw:
        return

    parts = _MATH_SPLIT_RE.split(raw)
    for part in parts:
        if not part:
            continue
        is_two_char = len(part) >= 4 and (
            (part.startswith("$$") and part.endswith("$$"))
            or (part.startswith(r"\[") and part.endswith(r"\]"))
            or (part.startswith(r"\(") and part.endswith(r"\)"))
        )
        is_single = (not is_two_char) and part.startswith("$") and part.endswith("$") and len(part) >= 2
        if is_two_char or is_single:
            inner = part[2:-2] if is_two_char else part[1:-1]
            omath_el = latex_to_omml_element(inner)
            if omath_el is not None:
                paragraph._p.append(omath_el)
                continue
            fallback_txt = clean_latex_to_text(part)
            r = paragraph.add_run(fallback_txt)
        else:
            r = paragraph.add_run(clean_latex_to_text(part))

        if bold:
            r.bold = True
        if italic:
            r.italic = True
        if font_size_pt:
            r.font.size = Pt(font_size_pt)
        if color_rgb is not None:
            r.font.color.rgb = color_rgb
