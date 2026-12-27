# -*- coding: utf-8 -*-
"""LaTeX-to-Unicode, Vietnamese slug & docx font helpers for Quanta Copilot."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn

_VN_TZ = timezone(timedelta(hours=7))

def _vn_now() -> datetime:
    """Trả về thời gian thực tế theo múi giờ Việt Nam (UTC+7) ổn định trên cả Windows lẫn container Linux UTC."""
    return datetime.now(_VN_TZ)



def clean_stray_u(text: str) -> str:
    """Loại bỏ ký tự rác 'Ư' sinh ra do lỗi token hóa trước dấu câu hoặc sau công thức toán."""
    if not text or not isinstance(text, str):
        return ""
    s = text
    # 1. Khử 'Ư' rác sau công thức toán học ($...$Ư. hoặc ).Ư? hoặc 5Ư.)
    s = re.sub(r'(\$[^$]*\$|[\)\]\}\d])\s*[Ưư](?=[\s:,\.\?!]|$)', r'\1', s)
    # 2. Khử 'Ư' đứng đơn lẻ giữa khoảng trắng hoặc trước dấu câu
    s = re.sub(r'(?<=\s)[Ưư](?=[\s:,\.\?!]|$)', '', s)
    s = re.sub(r'^[Ưư](?=[\s:,\.\?!])', '', s)
    # 3. Khử 'Ư' dính sau từ/kí tự không phải từ tiếng Việt hợp lệ chứa Ư trước dấu câu
    # Các từ tiếng Việt hợp lệ kết thúc bằng Ư: TƯ, SƯ, CƯ, HƯ, DƯ, THƯ, NHƯ (kể cả hoa/thường)
    valid_vietnamese_u_words = {'TƯ', 'SƯ', 'CƯ', 'HƯ', 'DƯ', 'THƯ', 'NHƯ', 'tư', 'sư', 'cư', 'hư', 'dư', 'thư', 'như'}
    def _strip_stray(m):
        full = m.group(1)
        word = full.split()[-1] if full else ""
        punct = m.group(2)
        if word in valid_vietnamese_u_words:
            return f"{full}{punct}"
        if full.endswith('Ư') or full.endswith('ư'):
            return f"{full[:-1]}{punct}"
        return f"{full}{punct}"
    s = re.sub(r'(\S+[Ưư])([:,\.\?!])', _strip_stray, s)
    return s


def clean_latex_to_text(text: str) -> str:
    """
    [SCRUM-145] Bộ chuyển đổi và làm sạch ký hiệu LaTeX sang Unicode Toán học trực quan cho Word (.docx).
    Chuyển đổi công thức $...$, phân số, căn, tích phân, ký hiệu Hy Lạp, chỉ số trên/dưới.
    """
    if not text or not isinstance(text, str):
        return ""

    s = clean_stray_u(str(text))

    # Khử lớp escape backslash kép từ JSON payload
    s = s.replace('\\\\', '\\')

    # Khử \neq và \notin kể cả khi bị decode thành ký tự xuống dòng \n kèm eq/otin
    s = re.sub(r'\\neq(?![a-zA-Z])|(?<=\s)\neq(?![a-zA-Z])|\n\s*eq(?![a-zA-Z])', ' ≠ ', s)
    s = re.sub(r'\\notin(?![a-zA-Z])|(?<=\s)\notin(?![a-zA-Z])|\n\s*otin(?![a-zA-Z])', ' ∉ ', s)
    s = re.sub(r'\\oint(?![a-zA-Z])', '∮', s)
    s = re.sub(r'\\iiint(?![a-zA-Z])', '∭', s)
    s = re.sub(r'\\iint(?![a-zA-Z])', '∬', s)

    # Tách khoảng trắng trước hàm nếu bị dính liền với biến số (vd: i\sin -> i \sin, i\cos -> i \cos)
    s = re.sub(r'([0-9a-zA-Zα-ωΑ-Ω])\\(sin|cos|tan|cot|arcsin|arccos|arctan|sinh|cosh|tanh|ln|log|exp)', r'\1 \\\2', s)

    # Bỏ các chỉ thị kích thước ngoặc LaTeX
    s = re.sub(r'\\(left|right)', '', s)

    # Thay thế căn bậc hai trước khi làm phân số để xử lý lồng nhau
    s = re.sub(r'\\sqrt\{([^{}]+)\}', r'√(\1)', s)
    s = re.sub(r'\\sqrt\[([^{}]+)\]\{([^{}]+)\}', r'^\1√(\2)', s)

    # Thay thế phân số \frac{a}{b} -> (a/b) (chạy 3 lần để xử lý phân số lồng nhau)
    for _ in range(3):
        s = re.sub(r'\\frac\{([^{}]+)\}\{([^{}]+)\}', r'(\1/\2)', s)

    # Ký hiệu toán học & Hy Lạp đầy đủ
    symbols_map = [
        (r'\\phi(?![a-zA-Z])', 'φ'), (r'\\varphi(?![a-zA-Z])', 'φ'), (r'\\Phi(?![a-zA-Z])', 'Φ'),
        (r'\\psi(?![a-zA-Z])', 'ψ'), (r'\\Psi(?![a-zA-Z])', 'Ψ'),
        (r'\\alpha(?![a-zA-Z])', 'α'), (r'\\beta(?![a-zA-Z])', 'β'), (r'\\gamma(?![a-zA-Z])', 'γ'), (r'\\delta(?![a-zA-Z])', 'δ'),
        (r'\\epsilon(?![a-zA-Z])', 'ε'), (r'\\theta(?![a-zA-Z])', 'θ'), (r'\\vartheta(?![a-zA-Z])', 'θ'), (r'\\Theta(?![a-zA-Z])', 'Θ'),
        (r'\\lambda(?![a-zA-Z])', 'λ'), (r'\\Lambda(?![a-zA-Z])', 'Λ'), (r'\\mu(?![a-zA-Z])', 'μ'),
        (r'\\pi(?![a-zA-Z])', 'π'), (r'\\sigma(?![a-zA-Z])', 'σ'), (r'\\Sigma(?![a-zA-Z])', 'Σ'), (r'\\tau(?![a-zA-Z])', 'τ'),
        (r'\\omega(?![a-zA-Z])', 'ω'), (r'\\Omega(?![a-zA-Z])', 'Ω'), (r'\\Delta(?![a-zA-Z])', 'Δ'), (r'\\Gamma(?![a-zA-Z])', 'Γ'),
        (r'\\eta(?![a-zA-Z])', 'η'), (r'\\rho(?![a-zA-Z])', 'ρ'), (r'\\varrho(?![a-zA-Z])', 'ρ'),
        (r'\\xi(?![a-zA-Z])', 'ξ'), (r'\\Xi(?![a-zA-Z])', 'Ξ'), (r'\\zeta(?![a-zA-Z])', 'ζ'), (r'\\chi(?![a-zA-Z])', 'χ'),
        (r'\\nu(?![a-zA-Z])', 'ν'), (r'\\kappa(?![a-zA-Z])', 'κ'), (r'\\upsilon(?![a-zA-Z])', 'υ'), (r'\\Upsilon(?![a-zA-Z])', 'Υ'),
        (r'\\times(?![a-zA-Z])', '×'), (r'\\div(?![a-zA-Z])', '÷'), (r'\\pm(?![a-zA-Z])', '±'), (r'\\mp(?![a-zA-Z])', '∓'),
        (r'\\le(q)?(?![a-zA-Z])', '≤'), (r'\\ge(q)?(?![a-zA-Z])', '≥'), (r'\\approx(?![a-zA-Z])', '≈'),
        (r'\\infty(?![a-zA-Z])', '∞'), (r'\\partial(?![a-zA-Z])', '∂'), (r'\\nabla(?![a-zA-Z])', '∇'),
        (r'\\int(?![a-zA-Z])', '∫'), (r'\\sum(?![a-zA-Z])', '∑'), (r'\\prod(?![a-zA-Z])', '∏'),
        (r'\\in(?![a-zA-Z])', '∈'), (r'\\subset(?![a-zA-Z])', '⊂'), (r'\\subseteq(?![a-zA-Z])', '⊆'),
        (r'\\supset(?![a-zA-Z])', '⊃'), (r'\\supseteq(?![a-zA-Z])', '⊇'), (r'\\setminus(?![a-zA-Z])', '∖'),
        (r'\\cap(?![a-zA-Z])', '∩'), (r'\\cup(?![a-zA-Z])', '∪'), (r'\\emptyset(?![a-zA-Z])', '∅'),
        (r'\\forall(?![a-zA-Z])', '∀'), (r'\\exists(?![a-zA-Z])', '∃'),
        (r'\\land(?![a-zA-Z])', '∧'), (r'\\wedge(?![a-zA-Z])', '∧'), (r'\\lor(?![a-zA-Z])', '∨'), (r'\\vee(?![a-zA-Z])', '∨'),
        (r'\\neg(?![a-zA-Z])', '¬'), (r'\\lnot(?![a-zA-Z])', '¬'), (r'\\sim(?![a-zA-Z])', '∼'),
        (r'\\rightarrow(?![a-zA-Z])', '→'), (r'\\leftarrow(?![a-zA-Z])', '←'), (r'\\to(?![a-zA-Z])', '→'),
        (r'\\Rightarrow(?![a-zA-Z])', '⇒'), (r'\\Leftrightarrow(?![a-zA-Z])', '⇔'), (r'\\leftrightarrow(?![a-zA-Z])', '↔'),
        (r'\\equiv(?![a-zA-Z])', '≡'), (r'\\oplus(?![a-zA-Z])', '⊕'), (r'\\bot(?![a-zA-Z])', '⊥'), (r'\\top(?![a-zA-Z])', '⊤'),
        (r'\\vdash(?![a-zA-Z])', '⊢'), (r'\\models(?![a-zA-Z])', '⊨'),
        (r'\\mathbb\{R\}', 'ℝ'), (r'\\mathbb\{N\}', 'ℕ'), (r'\\mathbb\{Z\}', 'ℤ'), (r'\\mathbb\{Q\}', 'ℚ'), (r'\\mathbb\{C\}', 'ℂ'),
        (r'\\log(?![a-zA-Z])', 'log'), (r'\\ln(?![a-zA-Z])', 'ln'), (r'\\lg(?![a-zA-Z])', 'lg'), (r'\\exp(?![a-zA-Z])', 'exp'),
        (r'\\sin(?![a-zA-Z])', 'sin'), (r'\\cos(?![a-zA-Z])', 'cos'), (r'\\tan(?![a-zA-Z])', 'tan'), (r'\\cot(?![a-zA-Z])', 'cot'),
        (r'\\arcsin(?![a-zA-Z])', 'arcsin'), (r'\\arccos(?![a-zA-Z])', 'arccos'), (r'\\arctan(?![a-zA-Z])', 'arctan'),
        (r'\\sinh(?![a-zA-Z])', 'sinh'), (r'\\cosh(?![a-zA-Z])', 'cosh'), (r'\\tanh(?![a-zA-Z])', 'tanh'),
        (r'\\lim(?![a-zA-Z])', 'lim'), (r'\\max(?![a-zA-Z])', 'max'), (r'\\min(?![a-zA-Z])', 'min'), (r'\\det(?![a-zA-Z])', 'det'),
        (r'\\cdot(?![a-zA-Z])', '·'), (r'\\bullet(?![a-zA-Z])', '•'),
        (r'\\circ(?![a-zA-Z])|\\degree(?![a-zA-Z])', '°'),
        (r'\\perp(?![a-zA-Z])', '⊥'), (r'\\parallel(?![a-zA-Z])', '∥'),
        (r'\\angle(?![a-zA-Z])', '∠'), (r'\\triangle(?![a-zA-Z])', '△'),
        (r'\\dots|\\ldots|\\cdots', '...'), (r'\\cong(?![a-zA-Z])', '≅'),
        (r'\\prime(?![a-zA-Z])', '′'),
        (r'\\%', '%'), (r'\\&', '&'), (r'\\_', '_'), (r'\\#', '#')
    ]
    for pattern, repl in symbols_map:
        s = re.sub(pattern, repl, s)

    # Xử lý độ: 2^\circ -> 2°, ^° -> °
    s = re.sub(r'\^°|\^\{\s*°\s*\}|\^\{\s*\\circ\s*\}', '°', s)

    # Tự động tách khoảng trắng số và e^ (vd: 5e^ -> 5 e^)
    s = re.sub(r'(\d)\s*(e\^)', r'\1 \2', s)

    # Thay thế lũy thừa số và biến Unicode siêu ký tự
    sup_map = {
        '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴',
        '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹',
        '+': '⁺', '-': '⁻', '=': '⁼', '(': '⁽', ')': '⁾',
        'n': 'ⁿ', 'i': 'ⁱ', 'a': 'ᵃ', 'b': 'ᵇ', 'c': 'ᶜ', 'd': 'ᵈ',
        'e': 'ᵉ', 'f': 'ᶠ', 'g': 'ᵍ', 'h': 'ʰ', 'j': 'ʲ', 'k': 'ᵏ',
        'l': 'ˡ', 'm': 'ᵐ', 'o': 'ᵒ', 'p': 'ᵖ', 'r': 'ʳ', 's': 'ˢ',
        't': 'ᵗ', 'u': 'ᵘ', 'v': 'ᵛ', 'w': 'ʷ', 'x': 'ˣ', 'y': 'ʸ', 'z': 'ᶻ',
        'α': 'ᵅ', 'β': 'ᵝ', 'γ': 'ᵞ', 'δ': 'ᵟ', 'ε': 'ᵋ', 'θ': 'ᶿ', 'φ': 'ᵠ', 'χ': 'ᵡ',
        '/': '⁄', ' ': ' '
    }

    def replace_sup(match):
        val = match.group(1).strip()
        if all(c in sup_map for c in val):
            return "".join(sup_map[c] for c in val)
        return f"^({val})"

    s = re.sub(r'\^\{([^{}]+)\}', replace_sup, s)
    s = re.sub(r'\^([0-9a-zA-Zα-ω])', lambda m: sup_map.get(m.group(1), f'^{m.group(1)}'), s)

    # Thay thế chỉ số dưới _{1} -> ₁, _1 -> ₁
    sub_map = {
        '0': '₀', '1': '₁', '2': '₂', '3': '₃', '4': '₄',
        '5': '₅', '6': '₆', '7': '₇', '8': '₈', '9': '₉',
        '+': '₊', '-': '₋', '=': '₌', '(': '₍', ')': '₎',
        'a': 'ₐ', 'e': 'ₑ', 'h': 'ₕ', 'i': 'ᵢ', 'j': 'ⱼ', 'k': 'ₖ',
        'l': 'ₗ', 'm': 'ₘ', 'n': 'ₙ', 'o': 'ₒ', 'p': 'ₚ', 'r': 'ᵣ',
        's': 'ₛ', 't': 'ₜ', 'u': 'ᵤ', 'v': 'ᵥ', 'x': 'ₓ'
    }

    def replace_sub(match):
        val = match.group(1).replace(' ', '')
        if all(c in sub_map for c in val):
            return "".join(sub_map[c] for c in val)
        return f"_({val})"

    s = re.sub(r'_\{([^{}]+)\}', replace_sub, s)
    s = re.sub(r'_([0-9a-zA-Z])', lambda m: sub_map.get(m.group(1), f'_{m.group(1)}'), s)

    # Xóa bỏ các ký tự dấu $ bao quanh công thức
    s = s.replace('$$', '').replace('$', '')

    # Xóa các lệnh định dạng thừa trong LaTeX (\text{...}, \mathbf{...}, \mathit{...})
    s = re.sub(r'\\(text|mathbf|mathit|mathrm|mathbb)\{([^{}]+)\}', r'\2', s)

    # Làm sạch khoảng trắng thừa và dấu ngoặc thoát
    s = re.sub(r'\\,', ' ', s)
    s = re.sub(r'\\;', ' ', s)
    s = re.sub(r'\\quad', '   ', s)
    s = re.sub(r'\\([{}])', r'\1', s)

    # Khử markdown bold/italic
    s = re.sub(r"\*\*(.*?)\*\*", r"\1", s)
    s = re.sub(r"__(.*?)__", r"\1", s)

    # Làm sạch lần cuối ký tự rác 'Ư'
    s = clean_stray_u(s)

    return s.strip()


def _clean_latex_for_word(text: str) -> str:
    """Tương thích ngược với tên hàm cũ."""
    return clean_latex_to_text(text)


def remove_vietnamese_diacritics(text: str) -> str:
    """Chuyển đổi chuỗi tiếng Việt có dấu sang không dấu chuẩn ASCII."""
    if not text:
        return ""
    vietnamese_map = {
        'đ': 'd', 'Đ': 'D',
    }
    s = "".join(vietnamese_map.get(c, c) for c in text)
    nfd = unicodedata.normalize('NFD', s)
    s = "".join(c for c in nfd if unicodedata.category(c) != 'Mn')
    return s


def slugify_vietnamese_filename(title: str, max_length: int = 48) -> str:
    """Chuyển đổi tiêu đề tiếng Việt thành slug tệp tin chuẩn ASCII không mất chữ cái có dấu."""
    ascii_title = remove_vietnamese_diacritics((title or "de_thi_quizgen").strip())
    clean_slug = re.sub(r"[^a-zA-Z0-9]+", "_", ascii_title).strip("_")
    clean_slug = re.sub(r"_+", "_", clean_slug)
    return clean_slug[:max_length].strip("_") or "de_thi_quizgen"


def resolve_option_label(correct_id: Any, options: List[Any]) -> str:
    """
    Ánh xạ mã đáp án kỹ thuật (opt-a, opt-1, 0, ...) sang chữ cái đáp án hiển thị chuẩn (A, B, C, D).
    """
    if not correct_id and not isinstance(correct_id, (int, str)):
        return "A"

    cid_str = str(correct_id).strip()

    # 1. Đối chiếu trực tiếp với options list
    for idx, opt in enumerate(options):
        if isinstance(opt, dict):
            opt_id = str(opt.get("id") or "").strip()
            opt_label = str(opt.get("label") or "").strip()
            if cid_str and (cid_str.lower() == opt_id.lower() or cid_str.lower() == opt_label.lower()):
                return opt_label.upper() if opt_label else chr(65 + idx)
            if opt_id and opt_id.lower() in (f"opt-{cid_str.lower()}", f"opt_{cid_str.lower()}"):
                return opt_label.upper() if opt_label else chr(65 + idx)
        elif str(opt).strip().lower() == cid_str.lower():
            return chr(65 + idx)

    # 2. Nếu là chữ cái đơn A-Z
    if len(cid_str) == 1 and cid_str.upper() in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        return cid_str.upper()

    # 3. Trích xuất chữ cái đáp án từ dạng bọc ngoặc hoặc văn bản (vd: "(B)", "[C]", "Đáp án B", "Phương án D", "Option A", "A.")
    m_bracket = re.search(r'(?:đáp án|phương án|câu|option|opt)?[\s:_]*[\(\[]?\s*([A-Za-z])\s*[\)\]\.]?(?:\s|$)', cid_str, re.IGNORECASE)
    if m_bracket:
        token = m_bracket.group(1).upper()
        if token in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            return token

    # 4. Bóc tách tiền tố opt- / option- (vd: opt-a, opt-0, opt-1)
    m = re.search(r'(?:opt|option)[-_]?([a-zA-Z0-9]+)', cid_str, re.IGNORECASE)
    if m:
        token = m.group(1).upper()
        if len(token) == 1 and token in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            return token
        if token.isdigit():
            idx_val = int(token)
            if 0 <= idx_val < len(options):
                return chr(65 + idx_val)
            elif idx_val >= 1 and (idx_val - 1) < len(options):
                return chr(65 + idx_val - 1)
            elif 0 <= idx_val < 26:
                return chr(65 + idx_val)

    # 5. Nếu là chỉ số số (0 -> A, 1 -> B)
    if cid_str.isdigit():
        num = int(cid_str)
        if 0 <= num < 26:
            return chr(65 + num)

    return "A"


def _set_element_fonts(rPr, font_name: str = "Times New Roman") -> None:
    """Ghi đè OpenXML w:rFonts bao gồm w:ascii, w:hAnsi, w:cs, w:eastAsia."""
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = parse_xml(
            f'<w:rFonts {nsdecls("w")} '
            f'w:ascii="{font_name}" w:hAnsi="{font_name}" '
            f'w:cs="{font_name}" w:eastAsia="{font_name}"/>'
        )
        rPr.append(rFonts)
    else:
        rFonts.set(qn('w:ascii'), font_name)
        rFonts.set(qn('w:hAnsi'), font_name)
        rFonts.set(qn('w:cs'), font_name)
        rFonts.set(qn('w:eastAsia'), font_name)


def set_run_font(run, font_name: str = "Times New Roman") -> None:
    """Áp dụng font Times New Roman trên mọi bảng mã OpenXML cho từng Run."""
    run.font.name = font_name
    rPr = run._r.get_or_add_rPr()
    _set_element_fonts(rPr, font_name)


def enforce_document_fonts(doc: Document, font_name: str = "Times New Roman") -> None:
    """Duyệt toàn bộ văn bản và bảng biểu để đảm bảo 100% runs mang đúng font OpenXML."""
    for p in doc.paragraphs:
        for r in p.runs:
            set_run_font(r, font_name)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    for r in p.runs:
                        set_run_font(r, font_name)

