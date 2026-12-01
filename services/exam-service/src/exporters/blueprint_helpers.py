from typing import Dict, Any, List, Tuple
import re


_EXPORTER_CTRL_LATEX = [
    ("\t", "t", r"an|anh|au|ext|heta|imes|o(?![a-zA-Z])|op|riangle|ilde|wo"),
    ("\x0c", "f", r"rac|orall|lat|rown"),
    ("\x08", "b", r"eta|ar|inom|egin|ot|ullet|ig"),
    ("\r", "r", r"ight|ho|angle|floor|ceil|m(?![a-zA-Z])"),
    ("\n", "n", r"eq|otin|ot(?![a-zA-Z])|u(?![a-zA-Z])|abla|mid|i(?![a-zA-Z])"),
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
    return res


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
            lbl = found.get("label", "A") if found else "A"
            answer_pairs.append(f"{l_idx + 1}-{lbl}")
        ans_label = ", ".join(answer_pairs)
    else:
        right_lines = [
            f"{labels[i] if i < len(labels) else str(i + 1)}. {p.get('rightText') or p.get('right_text') or ''}"
            for i, p in enumerate(pairs)
        ]
        ans_label = ", ".join([f"{i + 1}-{labels[i] if i < len(labels) else str(i + 1)}" for i in range(len(pairs))])
    return left_lines, right_lines, ans_label


def has_multipart_omr_types(questions: List[Dict[str, Any]]) -> bool:
    for q in questions:
        q_type = get_question_type(q)
        if q_type in ("TRUE_FALSE_GROUP", "SHORT_ANSWER", "MATCHING", "MULTIPLE_RESPONSE"):
            return True
    return False


def has_machine_scorable_omr(questions: List[Dict[str, Any]]) -> bool:
    """Trả về True nếu đề có ít nhất 1 câu trắc nghiệm / điền đáp án tô máy (không phải toàn bộ Tự luận)."""
    return any(get_question_type(q) != "ESSAY" for q in (questions or []))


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


def resolve_answer_key_and_explanation(q: Dict[str, Any]) -> Tuple[str, str]:
    q_type = get_question_type(q)
    base_exp = str(q.get("explanation") or "").strip()

    if q_type == "TRUE_FALSE_GROUP" or q.get("statements"):
        stmts = q.get("statements") or []
        lbl = " - ".join([f"{s.get('label', '')}:{'Đ' if s.get('isCorrect') else 'S'}" for s in stmts])
        return lbl or "Đ/S", base_exp

    if q_type == "SHORT_ANSWER":
        ans = q.get("shortAnswer") if q.get("shortAnswer") is not None else q.get("short_answer")
        return str(ans or "").strip() or "Trả lời ngắn", base_exp

    if q_type == "MATCHING":
        _, _, lbl = extract_matching_display(q)
        return lbl or "Ghép đôi", base_exp

    if q_type == "ESSAY":
        parts: List[str] = []
        sample = str(q.get("sampleAnswer") or q.get("sample_answer") or "").strip()
        if sample:
            parts.append(f"Bài giải mẫu:\n{sample}")
        rubric = q.get("essayRubric") or q.get("essay_rubric") or []
        if isinstance(rubric, list) and rubric:
            rb_lines = [f"- {rb.get('step', '')} ({rb.get('score', 0)} điểm)" for rb in rubric]
            parts.append("Thang điểm Rubric:\n" + "\n".join(rb_lines))
        if base_exp:
            parts.append(base_exp)
        return "Tự luận", "\n".join(parts)

    options = q.get("options") or []
    if q_type == "MULTIPLE_RESPONSE":
        c_ids = q.get("correctAnswerIds") or q.get("correct_answer_ids") or []
        matched = [str(o.get("label", "")) for o in options if o.get("id") in c_ids]
        if matched:
            return ", ".join(matched), base_exp

    correct_id = q.get("correct_answer_id") or q.get("correctAnswerId")
    correct_opt = next((o for o in options if o.get("id") == correct_id), None)
    lbl = correct_opt.get("label") if correct_opt else q.get("correctLabel", "A")
    return str(lbl or "A"), base_exp
