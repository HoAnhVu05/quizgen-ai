from typing import Dict, Any, List, Tuple, Optional
import re


_EXPORTER_CTRL_LATEX = [
    ("\t", "t", r"(?:an|anh|au|exttt|extbf|extit|extrm|extsf|ext|heta|imes|o|op|riangle|ilde|wo)(?![a-zA-Z])"),
    ("\x0c", "f", r"(?:rac|orall|lat|rown)(?![a-zA-Z])"),
    ("\x08", "b", r"(?:eta|ar|inom|egin|ot|ullet|ig)(?![a-zA-Z])"),
    ("\r", "r", r"(?:ight|ho|angle|floor|ceil|m)(?![a-zA-Z])"),
    ("\n", "n", r"(?:eq|otin|abla|mid)(?![a-zA-Z])"),
]


def repair_latex_control_chars(text: str) -> str:
    """Phục hồi các lệnh LaTeX bị nuốt mất backslash thành ký tự điều khiển (\t, \f, \b, \r, \n)."""
    if not text or not isinstance(text, str):
        return ""
    res = text
    for ctrl, letter, stems in _EXPORTER_CTRL_LATEX:
        if ctrl in res:
            res = re.sub(
                rf"{re.escape(ctrl)}({stems})",
                lambda m, lt=letter: f"\\{lt}{m.group(1)}",
                res,
            )
    if "\t" in res:
        res = re.sub(r"[ \t]*\t+[ \t]*", " ", res)
    res = re.sub(r"(^|[\s,(])\\t(any|and|he|his|hat|here|hat's)\b", r"\1\2", res)
    return res


_LATEX_SUP_MAP = {
    '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴',
    '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹',
    '+': '⁺', '-': '⁻', '=': '⁼', '(': '⁽', ')': '⁾',
    'n': 'ⁿ', 'i': 'ⁱ', 'a': 'ᵃ', 'b': 'ᵇ', 'c': 'ᶜ', 'd': 'ᵈ',
    'e': 'ᵉ', 'f': 'ᶠ', 'g': 'ᵍ', 'h': 'ʰ', 'j': 'ʲ', 'k': 'ᵏ',
    'l': 'ˡ', 'm': 'ᵐ', 'o': 'ᵒ', 'p': 'ᵖ', 'r': 'ʳ', 's': 'ˢ',
    't': 'ᵗ', 'u': 'ᵘ', 'v': 'ᵛ', 'w': 'ʷ', 'x': 'ˣ', 'y': 'ʸ', 'z': 'ᶻ',
    'α': 'ᵅ', 'β': 'ᵝ', 'γ': 'ᵞ', 'δ': 'ᵟ', 'ε': 'ᵋ', 'θ': 'ᶿ', 'φ': 'ᵠ', 'χ': 'ᵡ',
    '/': '⁄', ' ': ' ',
}

_LATEX_SUB_MAP = {
    '0': '₀', '1': '₁', '2': '₂', '3': '₃', '4': '₄',
    '5': '₅', '6': '₆', '7': '₇', '8': '₈', '9': '₉',
    '+': '₊', '-': '₋', '=': '₌', '(': '₍', ')': '₎',
    'a': 'ₐ', 'e': 'ₑ', 'h': 'ₕ', 'i': 'ᵢ', 'j': 'ⱼ', 'k': 'ₖ',
    'l': 'ₗ', 'm': 'ₘ', 'n': 'ₙ', 'o': 'ₒ', 'p': 'ₚ', 'r': 'ᵣ',
    's': 'ₛ', 't': 'ₜ', 'u': 'ᵤ', 'v': 'ᵥ', 'x': 'ₓ',
}

_LATEX_SYMBOLS_MAP = [
    (r'\\neq(?![a-zA-Z])|(?<=\s)\neq(?![a-zA-Z])|\n\s*eq(?![a-zA-Z])', ' ≠ '),
    (r'\\notin(?![a-zA-Z])|(?<=\s)\notin(?![a-zA-Z])|\n\s*otin(?![a-zA-Z])', ' ∉ '),
    (r'\\oint(?![a-zA-Z])', '∮'), (r'\\iiint(?![a-zA-Z])', '∭'), (r'\\iint(?![a-zA-Z])', '∬'),
    (r'\\phi(?![a-zA-Z])', 'φ'), (r'\\varphi(?![a-zA-Z])', 'φ'), (r'\\Phi(?![a-zA-Z])', 'Φ'),
    (r'\\psi(?![a-zA-Z])', 'ψ'), (r'\\Psi(?![a-zA-Z])', 'Ψ'),
    (r'\\alpha(?![a-zA-Z])', 'α'), (r'\\beta(?![a-zA-Z])', 'β'), (r'\\gamma(?![a-zA-Z])', 'γ'), (r'\\delta(?![a-zA-Z])', 'δ'),
    (r'\\epsilon(?![a-zA-Z])', 'ε'), (r'\\varepsilon(?![a-zA-Z])', 'ε'),
    (r'\\theta(?![a-zA-Z])', 'θ'), (r'\\vartheta(?![a-zA-Z])', 'θ'), (r'\\Theta(?![a-zA-Z])', 'Θ'),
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
    (r'\\neg(?![a-zA-Z])', '¬'), (r'\\lnot(?![a-zA-Z])', '¬'), (r'\\sim(?![a-zA-Z])', '∼'), (r'\\simeq(?![a-zA-Z])', '≃'),
    (r'\\implies(?![a-zA-Z])', '⇒'), (r'\\iff(?![a-zA-Z])', '⇔'), (r'\\mapsto(?![a-zA-Z])', '↦'), (r'\\propto(?![a-zA-Z])', '∝'),
    (r'\\rightarrow(?![a-zA-Z])', '→'), (r'\\leftarrow(?![a-zA-Z])', '←'), (r'\\to(?![a-zA-Z])', '→'),
    (r'\\Rightarrow(?![a-zA-Z])', '⇒'), (r'\\Leftrightarrow(?![a-zA-Z])', '⇔'), (r'\\leftrightarrow(?![a-zA-Z])', '↔'),
    (r'\\equiv(?![a-zA-Z])', '≡'), (r'\\oplus(?![a-zA-Z])', '⊕'), (r'\\bot(?![a-zA-Z])', '⊥'), (r'\\top(?![a-zA-Z])', '⊤'),
    (r'\\vdash(?![a-zA-Z])', '⊢'), (r'\\models(?![a-zA-Z])', '⊨'),
    (r'\\langle(?![a-zA-Z])', '⟨'), (r'\\rangle(?![a-zA-Z])', '⟩'),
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
    (r'\\%', '%'), (r'\\&', '&'), (r'\\_', '_'), (r'\\#', '#'),
]


def _convert_math_expr_to_unicode(expr: str) -> str:
    """Chuyển đổi nội dung bên trong $...$ hoặc công thức LaTeX sang Unicode dễ đọc."""
    s = expr
    s = re.sub(r'([0-9a-zA-Zα-ωΑ-Ω])\\(sin|cos|tan|cot|arcsin|arccos|arctan|sinh|cosh|tanh|ln|log|exp)', r'\1 \\\2', s)
    s = re.sub(r'\\(left|right)', '', s)
    for _ in range(3):
        s = re.sub(r'\\(text|texttt|textbf|textit|textrm|textsf|textsc|emph|underline|mathbf|mathit|mathrm|mathbb|mathcal|mathsf|operatorname|code)\{([^{}]*)\}', r'\2', s)
    s = re.sub(r'\\sqrt\{([^{}]+)\}', r'√(\1)', s)
    s = re.sub(r'\\sqrt\[([^{}]+)\]\{([^{}]+)\}', r'^\1√(\2)', s)
    for _ in range(3):
        s = re.sub(r'\\frac\{([^{}]+)\}\{([^{}]+)\}', r'(\1/\2)', s)
    for pattern, repl in _LATEX_SYMBOLS_MAP:
        s = re.sub(pattern, repl, s)
    s = re.sub(r'\^°|\^\{\s*°\s*\}|\^\{\s*\\circ\s*\}', '°', s)
    s = re.sub(r'([0-9a-zA-Zα-ωΑ-Ω])(arcsin|arccos|arctan|sinh|cosh|tanh|cot|(?<!arc)sin|(?<!arc)cos|(?<!arc)tan|ln|log|exp)', r'\1 \2', s)
    s = re.sub(r'(\d)\s*(e\^)', r'\1 \2', s)
    s = re.sub(r'(arcsin|arccos|arctan|sinh|cosh|tanh|cot|(?<!arc)sin(?!h)|(?<!arc)cos(?!h)|(?<!arc)tan(?!h)|ln|log|exp)\s*([α-ωΑ-Ωa-zA-Z])', r'\1 \2', s)

    def replace_sup(match):
        val = match.group(1).strip()
        if val and all(c in _LATEX_SUP_MAP for c in val):
            return "".join(_LATEX_SUP_MAP[c] for c in val)
        return f"^({val})"

    s = re.sub(r'\^\{([^{}]+)\}', replace_sup, s)
    s = re.sub(r'\^([0-9a-zA-Zα-ω])', lambda m: _LATEX_SUP_MAP.get(m.group(1), f'^{m.group(1)}'), s)

    def replace_sub(match):
        val = match.group(1).replace(' ', '')
        if val and all(c in _LATEX_SUB_MAP for c in val):
            return "".join(_LATEX_SUB_MAP[c] for c in val)
        return f"_({val})"

    s = re.sub(r'_\{([^{}]+)\}', replace_sub, s)
    # Chỉ chuyển _k dạng toán học ngắn (tránh làm hỏng snake_case trong code như max_val hay user_id)
    s = re.sub(r'(?<![a-zA-Z]{2})_([0-9])(?![a-zA-Z0-9_])', lambda m: _LATEX_SUB_MAP.get(m.group(1), f'_{m.group(1)}'), s)
    s = re.sub(r'(?<![a-zA-Z]{2})(?<=[A-Za-z0-9])_([a-zA-Z])(?![a-zA-Z0-9_])', lambda m: _LATEX_SUB_MAP.get(m.group(1), f'_{m.group(1)}'), s)
    s = re.sub(r'\\,|\\;|\\:|\\!', ' ', s)
    s = re.sub(r'\\quad|\\qquad', '   ', s)
    s = re.sub(r'\\([{}])', r'\1', s)
    return s


def clean_latex_to_text(text: str) -> str:
    """
    Chuyển đổi và làm sạch LaTeX / Markdown sang văn bản Unicode chuẩn xác cho Word (.docx) và PDF:
    - Bảo toàn định danh code snake_case (vd: `user_id`, `max_length`), bỏ dấu backtick Markdown và thẻ `\\texttt{...}`.
    - Chuyển các biểu thức toán `$ ... $` sang ký hiệu Unicode sắc nét (phân số, căn, chỉ số mũ/dưới).
    """
    if not text or not isinstance(text, str):
        return ""

    s = repair_latex_control_chars(text)
    s = s.replace('\\\\', '\\')

    # Gỡ các lệnh LaTeX bọc ngoài văn bản/code xuất hiện cả ngoài khối $...$ (như \texttt{...}, \textbf{...})
    s = re.sub(r'\\(?:verb|lstinline)\*?\|([^|]*)\|', r'\1', s)
    for _ in range(3):
        s = re.sub(r'\\(texttt|textbf|textit|textrm|textsf|textsc|emph|underline|text|mathbf|mathit|mathrm|mathbb|mathcal|mathsf|operatorname|code)\{([^{}]*)\}', r'\2', s)

    # Xử lý từng khối toán $$...$$ và $...$ riêng biệt để không làm hỏng snake_case trong văn bản/code
    def _replace_block_or_inline(match):
        token = match.group(0)
        if token.startswith('$$') and token.endswith('$$'):
            return _convert_math_expr_to_unicode(token[2:-2])
        if token.startswith(r'\[') and token.endswith(r'\]'):
            return _convert_math_expr_to_unicode(token[2:-2])
        if token.startswith(r'\(') and token.endswith(r'\)'):
            return _convert_math_expr_to_unicode(token[2:-2])
        if token.startswith('$') and token.endswith('$'):
            return _convert_math_expr_to_unicode(token[1:-1])
        return token

    math_pat = re.compile(r'(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?:\\\$|[^$\n])+\$)')
    if math_pat.search(s):
        s = math_pat.sub(_replace_block_or_inline, s)

    # Nếu vẫn còn lệnh LaTeX rời ngoài $...$ (không có dấu $ bao quanh), xử lý an toàn mà không đụng snake_case
    if '\\' in s:
        s = re.sub(r'\\sqrt\{([^{}]+)\}', r'√(\1)', s)
        for _ in range(3):
            s = re.sub(r'\\frac\{([^{}]+)\}\{([^{}]+)\}', r'(\1/\2)', s)
        for pattern, repl in _LATEX_SYMBOLS_MAP:
            s = re.sub(pattern, repl, s)
        s = re.sub(r'\\,|\\;|\\:|\\!', ' ', s)
        s = re.sub(r'\\quad|\\qquad', '   ', s)
        s = re.sub(r'\\([{}])', r'\1', s)

    # Bỏ dấu $ sót lại nếu bị lẻ cặp, bỏ Markdown inline backticks `code` và **bold**
    s = s.replace('$$', '').replace('$', '')
    s = re.sub(r'`([^`\n]+)`', r'\1', s)
    s = re.sub(r'\*\*([^*\n]+)\*\*', r'\1', s)
    return s.strip()


def get_question_type(q: Dict[str, Any]) -> str:
    q_type = q.get("questionType") or q.get("question_type")
    if q_type:
        return str(q_type).upper()
    if q.get("statements"):
        return "TRUE_FALSE_GROUP"
    if q.get("matchingPairs") or q.get("matching_pairs"):
        return "MATCHING"
    if q.get("essayRubric") or q.get("essay_rubric") or q.get("sampleAnswer") or q.get("sample_answer"):
        return "ESSAY"
    if q.get("shortAnswer") is not None or q.get("short_answer") is not None:
        return "SHORT_ANSWER"
    c_ids = q.get("correctAnswerIds") or q.get("correct_answer_ids")
    if isinstance(c_ids, list) and len(c_ids) > 1:
        return "MULTIPLE_RESPONSE"
    return "SINGLE_CHOICE"


def resolve_section_title(q: Dict[str, Any]) -> str:
    return str(q.get("sectionTitle") or q.get("section_title") or "").strip()


def extract_matching_display(q: Dict[str, Any]) -> Tuple[List[str], List[str], str]:
    pairs = q.get("matchingPairs") or q.get("matching_pairs") or []
    left_lines = [f"{i + 1}. {p.get('leftText') or p.get('left_text') or ''}" for i, p in enumerate(pairs)]
    shuffled_right = q.get("shuffledMatchingRight") or q.get("shuffled_matching_right")
    labels = ["A", "B", "C", "D", "E", "F"]
    if isinstance(shuffled_right, list) and shuffled_right:
        right_lines = [
            f"{item.get('label', labels[i] if i < len(labels) else str(i + 1))}. {item.get('text', '')}"
            for i, item in enumerate(shuffled_right)
        ]
        answer_pairs = []
        for l_idx in range(len(pairs)):
            found = next((r for r in shuffled_right if r.get("origIndex") == l_idx), None)
            lbl = found.get("label", "—") if found else "—"
            answer_pairs.append(f"{l_idx + 1}-{lbl}")
        ans_label = ", ".join(answer_pairs)
    else:
        right_lines = [
            f"{labels[i] if i < len(labels) else str(i + 1)}. {p.get('rightText') or p.get('right_text') or ''}"
            for i, p in enumerate(pairs)
        ]
        ans_label = ", ".join([f"{i + 1}-{labels[i] if i < len(labels) else str(i + 1)}" for i in range(len(pairs))])
    return left_lines, right_lines, ans_label


def resolve_answer_mode(q: Dict[str, Any], fallback_standard: Optional[str] = None) -> str:
    """
    Suy luận hình thức làm bài: 'MCQ_OMR' (4 lựa chọn A-D), 'OMR_2025' (Bộ GD 2025 Đ/S & số), hoặc 'WRITTEN' (Tự luận/giấy).
    Tương thích ngược cho dữ liệu cũ chưa gắn trường answerMode.
    """
    q_type = get_question_type(q)
    explicit = str(q.get("answerMode") or q.get("answer_mode") or "").strip().upper()
    if q_type == "ESSAY":
        return "WRITTEN"
    if q_type == "SINGLE_CHOICE":
        return "MCQ_OMR"
    if explicit in ("MCQ_OMR", "OMR_2025", "WRITTEN"):
        return explicit

    std = str(q.get("examStandard") or q.get("exam_standard") or fallback_standard or "UNIVERSITY_ABCD").strip().upper()
    opts = q.get("options") or []
    has_opts = isinstance(opts, list) and len(opts) >= 2

    if q_type == "MULTIPLE_RESPONSE":
        if not has_opts and q.get("statements"):
            return "WRITTEN"
        return "MCQ_OMR"
    if q_type in ("GROUP_PASSAGE", "MATCHING"):
        return "MCQ_OMR" if has_opts else "WRITTEN"
    if q_type in ("TRUE_FALSE_GROUP", "SHORT_ANSWER"):
        if has_opts:
            return "MCQ_OMR"
        return "OMR_2025" if std == "THPT_2025" else "WRITTEN"
    return "MCQ_OMR" if has_opts else "WRITTEN"


def partition_exam_questions(
    questions: List[Dict[str, Any]],
    fallback_standard: Optional[str] = None,
    preserve_order: bool = False,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], bool, bool]:
    """Tách đề thi hỗn hợp thành Khối OMR (Phần I) & Khối Tự luận/Giấy (Phần II), tôn trọng preserve_order nếu bật."""
    omr_qs: List[Dict[str, Any]] = []
    written_qs: List[Dict[str, Any]] = []
    has_omr_2025 = False
    for q in (questions or []):
        mode = resolve_answer_mode(q, fallback_standard)
        if mode == "OMR_2025":
            has_omr_2025 = True
        if mode in ("MCQ_OMR", "OMR_2025"):
            omr_qs.append(q)
        else:
            written_qs.append(q)
    ordered = list(questions or []) if preserve_order else (omr_qs + written_qs)
    has_mixed = len(omr_qs) > 0 and len(written_qs) > 0
    return omr_qs, written_qs, ordered, has_mixed, has_omr_2025


def get_part_aware_question_number(
    one_based_idx: int,
    omr_count: int,
    is_written: bool,
    part_numbering_mode: str = "restart",
) -> int:
    if not is_written or part_numbering_mode == "continuous":
        return one_based_idx
    return max(1, one_based_idx - omr_count)


def compute_section_aware_numbers(
    ordered_qs: List[Dict[str, Any]],
    exam_standard: Optional[str] = None,
    has_mixed_parts: bool = False,
    exam_lang: str = "vi",
    part_numbering_mode: str = "restart",
) -> List[int]:
    """Đánh số thứ tự từng câu theo từng Phần / Section (I, II, III, IV...) khi mode='restart'."""
    if not ordered_qs:
        return []
    if part_numbering_mode == "continuous":
        return list(range(1, len(ordered_qs) + 1))

    out: List[int] = []
    counter = 0
    prev_is_written: Optional[bool] = None
    prev_sec_hdr = ""

    for idx, q in enumerate(ordered_qs):
        is_w = resolve_answer_mode(q, exam_standard) == "WRITTEN"
        sec_hdr = normalize_section_header(resolve_section_title(q), has_mixed_parts, exam_lang)
        crossed_part = has_mixed_parts and prev_is_written is not None and is_w != prev_is_written
        crossed_section = bool(sec_hdr) and (idx == 0 or sec_hdr != prev_sec_hdr)
        if idx == 0 or crossed_part or crossed_section:
            counter = 1
        else:
            counter += 1
        out.append(counter)
        prev_is_written = is_w
        if sec_hdr:
            prev_sec_hdr = sec_hdr
        elif crossed_part:
            prev_sec_hdr = ""
    return out


def has_multipart_omr_types(questions: List[Dict[str, Any]], fallback_standard: Optional[str] = None) -> bool:
    """Chỉ dùng bảng OMR đa phần 2025 khi có câu hỏi thực sự ở chế độ OMR_2025."""
    for q in (questions or []):
        if resolve_answer_mode(q, fallback_standard) == "OMR_2025":
            return True
    return False


def has_machine_scorable_omr(questions: List[Dict[str, Any]], fallback_standard: Optional[str] = None) -> bool:
    """Trả về True nếu đề có ít nhất 1 câu trắc nghiệm / tô máy (MCQ_OMR hoặc OMR_2025)."""
    return any(resolve_answer_mode(q, fallback_standard) in ("MCQ_OMR", "OMR_2025") for q in (questions or []))


def resolve_image_layout(q: Dict[str, Any]) -> Tuple[float, str]:
    """Lấy phần trăm bề rộng ảnh (20..100, mặc định 60) và căn lề ('left' | 'center' | 'right')."""
    raw_w = q.get("imageWidthPct") if q.get("imageWidthPct") is not None else q.get("image_width_pct")
    try:
        width_pct = float(raw_w) if raw_w is not None else 60.0
    except (ValueError, TypeError):
        width_pct = 60.0
    width_pct = max(20.0, min(100.0, width_pct))

    raw_align = str(q.get("imageAlign") or q.get("image_align") or "center").strip().lower()
    align = raw_align if raw_align in ("left", "center", "right") else "center"
    return width_pct, align


def resolve_image_offset(q: Dict[str, Any]) -> float:
    """Lấy vị trí ngang tùy biến của ảnh (0.0=Trái, 50.0=Giữa, 100.0=Phải)."""
    raw_off = q.get("imageOffsetPct") if q.get("imageOffsetPct") is not None else q.get("image_offset_pct")
    if raw_off is not None:
        try:
            return max(0.0, min(100.0, float(raw_off)))
        except (ValueError, TypeError):
            pass
    _, align = resolve_image_layout(q)
    if align == "left":
        return 0.0
    if align == "right":
        return 100.0
    return 50.0


_VI_DIACRITIC_RE = re.compile(
    r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ"
    r"ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ]"
)


def is_text_vietnamese(text: str) -> bool:
    return bool(text and _VI_DIACRITIC_RE.search(text))


def detect_exam_language(
    questions: List[Dict[str, Any]],
    subject: str = "",
    exam_title: str = "",
    explicit_lang: Optional[str] = None,
) -> str:
    """Tự động nhận diện ngôn ngữ đề thi ('vi' | 'en') từ nội dung câu hỏi để đồng bộ khung đề, Đúng/Sai và đáp án."""
    exp = str(explicit_lang or "").strip().lower()
    if exp in ("vi", "en"):
        return exp
    sample_qs = (questions or [])[:15]
    if not sample_qs:
        return "vi" if (is_text_vietnamese(subject) or is_text_vietnamese(exam_title)) else "en"
    vi_q_cnt = 0
    non_empty_cnt = 0
    for q in sample_qs:
        parts = [str(q.get("question") or q.get("question_text") or "")]
        for o in (q.get("options") or [])[:4]:
            if isinstance(o, dict):
                parts.append(str(o.get("text") or ""))
        for s in (q.get("statements") or [])[:4]:
            if isinstance(s, dict):
                parts.append(str(s.get("text") or ""))
        combined = " ".join(parts).strip()
        if len(combined) >= 5:
            non_empty_cnt += 1
            if is_text_vietnamese(combined):
                vi_q_cnt += 1
    if non_empty_cnt == 0:
        return "vi"
    return "vi" if (vi_q_cnt * 2 >= non_empty_cnt) else "en"


def format_tf_option_text_for_lang(text: str, exam_lang: str) -> str:
    if exam_lang == "vi" or not text:
        return text
    s = re.sub(r"([a-dA-D])\s*-\s*Đ\b", r"\1-T", text)
    s = re.sub(r"([a-dA-D])\s*-\s*S\b", r"\1-F", s)
    return s


_EN_TO_VI_SECTION_MAP = [
    ("vocabulary, grammar & sentence arrangement", "TỪ VỰNG, NGỮ PHÁP & SẮP XẾP CÂU"),
    ("vocabulary & grammar", "TỪ VỰNG & NGỮ PHÁP"),
    ("reading comprehension (mcqs)", "ĐỌC HIỂU (TRẮC NGHIỆM)"),
    ("reading comprehension", "ĐỌC HIỂU"),
    ("open cloze test", "ĐIỀN TỪ VÀO ĐOẠN VĂN (CLOZE)"),
    ("cloze test", "ĐIỀN TỪ VÀO ĐOẠN VĂN (CLOZE)"),
    ("reading passage / cloze questions", "BÀI ĐỌC HIỂU / ĐIỀN KHUYẾT"),
    ("multiple choice questions", "CÂU HỎI TRẮC NGHIỆM KHÁCH QUAN"),
    ("objective multiple choice", "TRẮC NGHIỆM KHÁCH QUAN"),
    ("true / false evaluation", "ĐÁNH GIÁ ĐÚNG / SAI"),
    ("true/false evaluation", "ĐÁNH GIÁ ĐÚNG / SAI"),
    ("short answer questions", "CÂU HỎI TRẢ LỜI NGẮN"),
    ("matching questions", "CÂU HỎI GHÉP ĐÔI"),
    ("essay / constructed response", "TỰ LUẬN / VIẾT CÂU TRẢ LỜI"),
    ("constructed response", "TỰ LUẬN / VIẾT CÂU TRẢ LỜI"),
]


def normalize_section_header(
    sec_title: str,
    has_mixed_parts: bool,
    exam_lang: str = "vi",
) -> str:
    """Loại bỏ tiền tố 'PHẦN I:' lặp lại ngay dưới banner Part I và Việt hóa/Anh hóa tiêu đề section mặc định."""
    s = (sec_title or "").strip()
    if not s:
        return ""
    if has_mixed_parts:
        s = re.sub(r"^(?:PHẦN|PART)\s+(?:[IVXLCDM]+|\d+)\s*[:\.\-–]\s*", "", s, flags=re.IGNORECASE).strip()
    low = s.lower()
    if exam_lang == "en":
        if any(k in low for k in ("nhiều phương án lựa chọn", "trắc nghiệm đơn", "trắc nghiệm 4 lựa chọn", "trắc nghiệm khách quan")):
            return "MULTIPLE CHOICE QUESTIONS" if has_mixed_parts else "PART I: MULTIPLE CHOICE QUESTIONS"
        if "từ vựng" in low and "ngữ pháp" in low:
            return "VOCABULARY, GRAMMAR & SENTENCE ARRANGEMENT"
        if "đúng / sai" in low or "đúng/sai" in low:
            return "TRUE / FALSE EVALUATION"
        if "trả lời ngắn" in low or "tự luận ngắn" in low or "điền khuyết" in low:
            return "SHORT ANSWER QUESTIONS"
        if "ghép đôi" in low or "nối cột" in low:
            return "MATCHING QUESTIONS"
        if "đọc hiểu" in low or "đục lỗ" in low or "bài đọc" in low:
            return "READING PASSAGE / CLOZE QUESTIONS"
        if "tự luận" in low:
            return "ESSAY / CONSTRUCTED RESPONSE"
    else:
        stripped = re.sub(r"^(?:PHẦN|PART)\s+(?:[IVXLCDM]+|\d+)\s*[:\.\-–]\s*", "", low, flags=re.IGNORECASE).strip()
        for en_key, vi_val in _EN_TO_VI_SECTION_MAP:
            if en_key in stripped:
                return vi_val
    return s


def resolve_essay_line_config(q: Dict[str, Any]) -> Tuple[int, str, int]:
    """Trả về (số dòng chấm 0..500, mật độ 'compact'|'normal'|'wide', độ rộng % 30..100)."""
    raw_lines = q.get("answerLines") if q.get("answerLines") is not None else q.get("answer_lines")
    try:
        line_count = int(raw_lines) if raw_lines is not None else 3
    except Exception:
        line_count = 3
    line_count = max(0, min(500, line_count))

    raw_spacing = str(q.get("answerLineSpacing") or q.get("answer_line_spacing") or "normal").strip().lower()
    if raw_spacing not in ("compact", "normal", "wide"):
        raw_spacing = "normal"

    raw_width = q.get("answerLineWidthPct") if q.get("answerLineWidthPct") is not None else q.get("answer_line_width_pct")
    try:
        width_pct = int(raw_width) if raw_width is not None else 100
    except Exception:
        width_pct = 100
    width_pct = max(30, min(100, width_pct))
    return line_count, raw_spacing, width_pct


def should_use_two_col_options(options: List[Dict[str, Any]]) -> bool:
    """Hiển thị 2 cột A/B | C/D khi đáp án gọn giống lưới Preview Bước 4."""
    if not options or len(options) > 6:
        return False
    for opt in options:
        txt = clean_latex_to_text(str(opt.get("text") or opt.get("content") or ""))
        if len(txt) > 130 or "\n" in txt or "$$" in str(opt.get("text") or ""):
            return False
    return True


def resolve_answer_key_and_explanation(
    q: Dict[str, Any],
    fallback_standard: Optional[str] = None,
    exam_lang: str = "vi",
) -> Tuple[str, str]:
    q_type = get_question_type(q)
    q_mode = resolve_answer_mode(q, fallback_standard)
    base_exp = str(q.get("explanation") or "").strip()
    is_en = exam_lang == "en"
    t_tok = "T" if is_en else "Đ"
    f_tok = "F" if is_en else "S"

    if q_mode == "MCQ_OMR":
        options = q.get("options") or []
        if q_type == "MULTIPLE_RESPONSE":
            c_ids = q.get("correctAnswerIds") or q.get("correct_answer_ids") or []
            matched = [str(o.get("label", "")) for o in options if o.get("id") in c_ids]
            if matched:
                return ", ".join(matched), base_exp
        correct_id = str(q.get("correct_answer_id") or q.get("correctAnswerId") or "").strip()
        correct_opt = (next((o for o in options if str(o.get("id") or "").strip().lower() == correct_id.lower()), None) if correct_id else None) or next((o for o in options if (o.get("isCorrect") if "isCorrect" in o else o.get("is_correct"))), None)
        lbl = (correct_opt.get("label") if correct_opt else q.get("correctLabel")) or "—"
        if q_type == "TRUE_FALSE_GROUP" and q.get("statements"):
            tf_detail = " - ".join([f"{s.get('label', '')}:{t_tok if (s.get('isCorrect') if 'isCorrect' in s else s.get('is_correct')) else f_tok}" for s in (q.get("statements") or [])])
            base_exp = f"{tf_detail}. {base_exp}".strip() if tf_detail else base_exp
        elif q_type == "MATCHING" and q.get("matchingPairs"):
            _, _, m_detail = extract_matching_display(q)
            prefix_lbl = "Correct pairs:" if is_en else "Ghép cặp chuẩn:"
            base_exp = f"{prefix_lbl} {m_detail}. {base_exp}".strip() if m_detail else base_exp
        return str(lbl), base_exp

    if q_type == "TRUE_FALSE_GROUP":
        stmts = q.get("statements") or []
        lbl = " - ".join([f"{s.get('label', '')}:{t_tok if (s.get('isCorrect') if 'isCorrect' in s else s.get('is_correct')) else f_tok}" for s in stmts])
        return lbl or ("T/F" if is_en else "Đ/S"), base_exp

    if q_type == "SHORT_ANSWER" or q_type == "GROUP_PASSAGE":
        ans = q.get("shortAnswer") if q.get("shortAnswer") is not None else (q.get("short_answer") if q.get("short_answer") is not None else q.get("sampleAnswer"))
        return str(ans or "").strip() or ("Written" if is_en else "Điền tay"), base_exp

    if q_type == "MATCHING":
        _, _, lbl = extract_matching_display(q)
        return lbl or ("Matching" if is_en else "Ghép đôi"), base_exp

    if q_type == "ESSAY" or q_type == "MULTIPLE_RESPONSE":
        parts: List[str] = []
        sample = str(q.get("sampleAnswer") or q.get("sample_answer") or "").strip()
        if sample:
            parts.append(("Sample solution:\n" if is_en else "Bài giải mẫu:\n") + sample)
        rubric = q.get("essayRubric") or q.get("essay_rubric") or []
        if isinstance(rubric, list) and rubric:
            pt_lbl = "pts" if is_en else "điểm"
            rb_lines = [f"- {rb.get('step', '')} ({rb.get('score', 0)} {pt_lbl})" for rb in rubric]
            parts.append(("Scoring Rubric:\n" if is_en else "Thang điểm Rubric:\n") + "\n".join(rb_lines))
        if base_exp:
            parts.append(base_exp)
        return ("Essay" if is_en else "Tự luận"), "\n".join(parts)

    options = q.get("options") or []
    correct_id = str(q.get("correct_answer_id") or q.get("correctAnswerId") or "").strip()
    correct_opt = (next((o for o in options if str(o.get("id") or "").strip().lower() == correct_id.lower()), None) if correct_id else None) or next((o for o in options if (o.get("isCorrect") if "isCorrect" in o else o.get("is_correct"))), None)
    lbl = (correct_opt.get("label") if correct_opt else q.get("correctLabel")) or "—"
    return str(lbl), base_exp
