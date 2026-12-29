import base64
import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple
from xml.dom import minidom

from .blueprint_helpers import (
    detect_exam_language,
    get_question_type,
    partition_exam_questions,
    repair_latex_control_chars,
    resolve_answer_key_and_explanation,
)

# Exact Moodle-accepted positive fractions for multiple-response questions
_MOODLE_FRACTIONS = {
    1: "100", 2: "50", 3: "33.33333", 4: "25", 5: "20",
    6: "16.66667", 7: "14.28571", 8: "12.5", 9: "11.11111", 10: "10",
}


def _moodle_fraction_for_count(correct_count: int) -> str:
    if correct_count <= 0:
        return "0"
    if correct_count in _MOODLE_FRACTIONS:
        return _MOODLE_FRACTIONS[correct_count]
    return f"{100.0 / correct_count:.5f}".rstrip("0").rstrip(".")


_INLINE_LATEX_RE = re.compile(
    r"(\$\$[\s\S]*?\$\$|\\\$)|(?<!\\)\$(?!\$)(?!\s)([^$\n]+?)(?<!\s)(?<!\\)\$(?!\$)"
)


def _normalize_latex_for_moodle(text: str) -> str:
    """Convert inline $...$ delimiters to \\(...\\) for Moodle MathJax while preserving $$...$$ and \\$."""
    def _replace(match: re.Match) -> str:
        preserved = match.group(1)
        if preserved is not None:
            return preserved
        inner = match.group(2)
        return f"\\({inner}\\)"

    return _INLINE_LATEX_RE.sub(_replace, text)


def _register_cdata_slot(raw_html: str, cdata_slots: List[Tuple[str, str]]) -> str:
    """Register raw HTML and return a pure-ASCII placeholder token replaced after XML escaping."""
    safe = str(raw_html or "").replace("]]>", "]]]]><![CDATA[>")
    token = f"__QUIZGEN_CDATA_SLOT_{len(cdata_slots)}__"
    cdata_slots.append((token, safe))
    return token


def _serialize_quiz_xml(quiz_el: ET.Element, cdata_slots: List[Tuple[str, str]]) -> str:
    rough = ET.tostring(quiz_el, encoding="utf-8").decode("utf-8")
    parsed = minidom.parseString(rough.encode("utf-8"))
    pretty = parsed.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
    for token, safe_html in cdata_slots:
        pretty = pretty.replace(token, f"<![CDATA[{safe_html}]]>")
    return pretty


class MoodleXMLExporter:
    """
    Bộ xuất đề thi chuẩn Moodle Question XML (.xml) cho UTH Courses (courses.ut.edu.vn).
    Hỗ trợ đầy đủ 7 dạng câu hỏi trong QuizGen AI:
    SINGLE_CHOICE, MULTIPLE_RESPONSE, TRUE_FALSE_GROUP, SHORT_ANSWER, MATCHING, ESSAY, GROUP_PASSAGE.
    Bảo toàn công thức LaTeX cho MathJax và nhúng ảnh base64 qua @@PLUGINFILE@@/.
    """

    @staticmethod
    def _clean_preserve_latex(text: Any) -> str:
        repaired = repair_latex_control_chars(str(text or "")).strip()
        return _normalize_latex_for_moodle(repaired)

    @staticmethod
    def _resolve_media_file(img_source: Any) -> Optional[Tuple[str, str]]:
        if not img_source:
            return None
        src_str = str(img_source).strip()
        raw: Optional[bytes] = None
        if src_str.startswith("data:image/") and ";base64," in src_str:
            try:
                raw = base64.b64decode(src_str.split(";base64,", 1)[1])
            except Exception:
                raw = None
        if raw is None:
            try:
                from .word_exporter import WordExamExporter

                res = WordExamExporter._resolve_image_stream(img_source)
                if res:
                    raw = res[0].getvalue()
            except Exception:
                raw = None
        if not raw:
            return None
        ext = "jpg" if raw[:3] == b"\xff\xd8\xff" else "png"
        digest = hashlib.sha256(raw).hexdigest()[:12]
        filename = f"img_{digest}.{ext}"
        b64 = base64.b64encode(raw).decode("ascii")
        return filename, b64

    @classmethod
    def _build_question_html_and_files(cls, q: Dict[str, Any]) -> Tuple[str, List[Tuple[str, str]]]:
        parts: List[str] = []
        embedded_files: List[Tuple[str, str]] = []

        passage_data = q.get("passageData") or q.get("passage_data")
        if isinstance(passage_data, dict) and passage_data.get("content"):
            p_title = html.escape(cls._clean_preserve_latex(passage_data.get("title") or "Bài đọc dùng chung"))
            p_content = html.escape(cls._clean_preserve_latex(passage_data.get("content") or "")).replace("\n", "<br/>")
            p_img_html = ""
            p_img_ref = passage_data.get("imageUrl") or passage_data.get("image_url")
            resolved_p_img = cls._resolve_media_file(p_img_ref)
            if resolved_p_img:
                fname, b64 = resolved_p_img
                embedded_files.append((fname, b64))
                p_img_html = f'<p><img src="@@PLUGINFILE@@/{fname}" alt="passage-diagram" style="max-width:100%;height:auto;"/></p>'
            parts.append(f"<div><strong>{p_title}</strong><p>{p_content}</p>{p_img_html}</div>")

        q_content = html.escape(cls._clean_preserve_latex(q.get("question") or q.get("question_text") or "")).replace("\n", "<br/>")
        parts.append(f"<p>{q_content}</p>")

        q_img_ref = (
            q.get("imageUrl") or q.get("image_url") or q.get("imagePath") or q.get("image_path")
            or q.get("diagramUrl") or q.get("diagram_url") or q.get("image")
        )
        resolved_q_img = cls._resolve_media_file(q_img_ref)
        if resolved_q_img:
            fname, b64 = resolved_q_img
            embedded_files.append((fname, b64))
            cap = html.escape(cls._clean_preserve_latex(q.get("imageCaption") or q.get("image_caption") or "figure"))
            parts.append(f'<p><img src="@@PLUGINFILE@@/{fname}" alt="{cap}" style="max-width:100%;height:auto;"/></p>')

        return "".join(parts), embedded_files

    @staticmethod
    def _append_question_common(
        q_node: ET.Element, name_text: str, q_html: str, embedded_files: List[Tuple[str, str]],
        default_grade: float, general_feedback_html: str, cdata_slots: List[Tuple[str, str]],
        include_files: bool = True,
    ) -> ET.Element:
        name_el = ET.SubElement(q_node, "name")
        ET.SubElement(name_el, "text").text = name_text

        qtext_el = ET.SubElement(q_node, "questiontext", format="html")
        ET.SubElement(qtext_el, "text").text = _register_cdata_slot(q_html, cdata_slots)
        if include_files:
            for fname, b64 in embedded_files:
                f_el = ET.SubElement(qtext_el, "file", name=fname, path="/", encoding="base64")
                f_el.text = b64

        gf_el = ET.SubElement(q_node, "generalfeedback", format="html")
        ET.SubElement(gf_el, "text").text = _register_cdata_slot(general_feedback_html, cdata_slots) if general_feedback_html else ""

        ET.SubElement(q_node, "defaultgrade").text = f"{default_grade:.7f}"
        ET.SubElement(q_node, "penalty").text = "0.3333333"
        ET.SubElement(q_node, "hidden").text = "0"
        return qtext_el

    @staticmethod
    def _parse_options(q: Dict[str, Any]) -> List[Dict[str, Any]]:
        options = q.get("options") or []
        if isinstance(options, str):
            try:
                options = json.loads(options)
            except Exception:
                options = []
        return options if isinstance(options, list) else []

    @classmethod
    def export_moodle_xml(
        cls, title: str, questions: List[Dict[str, Any]],
        exam_standard: Optional[str] = None, exam_language: Optional[str] = None,
        include_explanation: bool = True, true_false_mode: str = "cloze",
        category_name: Optional[str] = None, include_category: bool = True,
    ) -> str:
        """
        Xuất bộ câu hỏi sang chuỗi Moodle Question XML UTF-8 hợp lệ 100%.
        - `true_false_mode`: 'cloze' (1 câu Cloze giữ đủ 4 ý a,b,c,d) hoặc 'split' (tách mỗi ý thành 1 câu truefalse).
        - `include_category`: True để chèn <question type="category"> (tắt khi người dùng đã chọn categoryId cụ thể).
        """
        exam_lang = detect_exam_language(questions, title, title, explicit_lang=exam_language)
        is_en = exam_lang == "en"
        _, _, ordered_qs, _, _ = partition_exam_questions(questions, exam_standard)

        quiz = ET.Element("quiz")
        cdata_slots: List[Tuple[str, str]] = []
        if include_category:
            cat_label = (category_name or title or "QuizGen_AI_Export").replace("/", " - ").strip()
            cat_node = ET.SubElement(quiz, "question", type="category")
            cat_el = ET.SubElement(cat_node, "category")
            ET.SubElement(cat_el, "text").text = f"$course$/top/{cat_label}"

        for idx, q in enumerate(ordered_qs, 1):
            q_type = get_question_type(q)
            bloom = cls._clean_preserve_latex(q.get("bloom_level") or q.get("bloomLevel") or "Nhận biết")
            try:
                points = float(q.get("points") or 1.0)
            except Exception:
                points = 1.0

            q_html, embedded_files = cls._build_question_html_and_files(q)
            _, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)
            exp_clean = cls._clean_preserve_latex(full_exp)
            gf_html = f"<p>{html.escape(exp_clean).replace(chr(10), '<br/>')}</p>" if (include_explanation and exp_clean) else ""

            if q_type == "GROUP_PASSAGE":
                passage_data = q.get("passageData") or q.get("passage_data") or {}
                options = cls._parse_options(q)
                short_ans = cls._clean_preserve_latex(q.get("shortAnswer") or q.get("short_answer") or "")
                if not options and not short_ans:
                    desc_node = ET.SubElement(quiz, "question", type="description")
                    cls._append_question_common(
                        desc_node, f"Đoạn đọc {idx:02d} - [{bloom}]", q_html, embedded_files, 0.0, gf_html, cdata_slots,
                    )
                    continue
                if short_ans and not options:
                    q_type = "SHORT_ANSWER"
                else:
                    q_type = "SINGLE_CHOICE"

            if q_type == "TRUE_FALSE_GROUP":
                stmts = q.get("statements") or []
                if true_false_mode == "split" and stmts:
                    true_lbl = "True" if is_en else "Đúng"
                    false_lbl = "False" if is_en else "Sai"
                    for s_idx, st in enumerate(stmts):
                        s_label = str(st.get("label") or chr(97 + s_idx))
                        s_text = html.escape(cls._clean_preserve_latex(st.get("text") or "")).replace("\n", "<br/>")
                        is_corr = bool(st.get("isCorrect") if "isCorrect" in st else st.get("is_correct"))
                        s_exp = cls._clean_preserve_latex(st.get("explanation") or exp_clean)
                        s_gf = f"<p>{html.escape(s_exp)}</p>" if (include_explanation and s_exp) else ""
                        tf_node = ET.SubElement(quiz, "question", type="truefalse")
                        combined_html = f"{q_html}<p><strong>{html.escape(s_label)})</strong> {s_text}</p>"
                        cls._append_question_common(
                            tf_node, f"Câu {idx:02d}{s_label} - [TRUE_FALSE] - {bloom}", combined_html,
                            embedded_files, round(points / max(len(stmts), 1), 4), s_gf, cdata_slots,
                        )
                        t_ans = ET.SubElement(tf_node, "answer", fraction="100" if is_corr else "0", format="moodle_auto_format")
                        ET.SubElement(t_ans, "text").text = "true"
                        f_ans = ET.SubElement(tf_node, "answer", fraction="0" if is_corr else "100", format="moodle_auto_format")
                        ET.SubElement(f_ans, "text").text = "false"
                        if s_exp and include_explanation:
                            fb_t = ET.SubElement(t_ans, "feedback", format="html")
                            ET.SubElement(fb_t, "text").text = _register_cdata_slot(f"<p>{true_lbl}</p>", cdata_slots)
                            fb_f = ET.SubElement(f_ans, "feedback", format="html")
                            ET.SubElement(fb_f, "text").text = _register_cdata_slot(f"<p>{false_lbl}</p>", cdata_slots)
                    continue

                # Default: Cloze preserving all 4 statements inside 1 question
                true_lbl = "True" if is_en else "Đúng"
                false_lbl = "False" if is_en else "Sai"
                stmt_blocks = []
                for s_idx, st in enumerate(stmts):
                    s_label = html.escape(str(st.get("label") or chr(97 + s_idx)))
                    s_text = html.escape(cls._clean_preserve_latex(st.get("text") or "")).replace("\n", "<br/>")
                    is_corr = bool(st.get("isCorrect") if "isCorrect" in st else st.get("is_correct"))
                    cloze_token = f"{{1:MULTICHOICE:%100%{true_lbl}~%0%{false_lbl}}}" if is_corr else f"{{1:MULTICHOICE:%0%{true_lbl}~%100%{false_lbl}}}"
                    stmt_blocks.append(f"<p><strong>{s_label})</strong> {s_text} &rarr; {cloze_token}</p>")
                cloze_node = ET.SubElement(quiz, "question", type="cloze")
                cls._append_question_common(
                    cloze_node, f"Câu {idx:02d} - [TRUE_FALSE_GROUP] - {bloom}",
                    f"{q_html}{''.join(stmt_blocks)}", embedded_files, points, gf_html, cdata_slots,
                )
                continue

            if q_type == "SHORT_ANSWER":
                sa_node = ET.SubElement(quiz, "question", type="shortanswer")
                cls._append_question_common(
                    sa_node, f"Câu {idx:02d} - [SHORT_ANSWER] - {bloom}", q_html,
                    embedded_files, points, gf_html, cdata_slots,
                )
                ET.SubElement(sa_node, "usecase").text = "0"
                raw_ans = cls._clean_preserve_latex(q.get("shortAnswer") or q.get("short_answer") or q.get("sampleAnswer") or "")
                ans_candidates = [a.strip() for a in raw_ans.split(";") if a.strip()] or [raw_ans or ""]
                for ans_val in ans_candidates:
                    ans_el = ET.SubElement(sa_node, "answer", fraction="100", format="moodle_auto_format")
                    ET.SubElement(ans_el, "text").text = ans_val
                continue

            if q_type == "MATCHING":
                match_node = ET.SubElement(quiz, "question", type="matching")
                cls._append_question_common(
                    match_node, f"Câu {idx:02d} - [MATCHING] - {bloom}", q_html,
                    embedded_files, points, gf_html, cdata_slots,
                )
                ET.SubElement(match_node, "shuffleanswers").text = "true"
                pairs = q.get("matchingPairs") or q.get("matching_pairs") or []
                for p in pairs:
                    left_t = html.escape(cls._clean_preserve_latex(p.get("leftText") or p.get("left_text") or "")).replace("\n", "<br/>")
                    right_t = cls._clean_preserve_latex(p.get("rightText") or p.get("right_text") or "")
                    subq = ET.SubElement(match_node, "subquestion", format="html")
                    ET.SubElement(subq, "text").text = _register_cdata_slot(f"<p>{left_t}</p>", cdata_slots)
                    ans_el = ET.SubElement(subq, "answer")
                    ET.SubElement(ans_el, "text").text = right_t
                continue

            if q_type == "ESSAY":
                essay_node = ET.SubElement(quiz, "question", type="essay")
                cls._append_question_common(
                    essay_node, f"Câu {idx:02d} - [ESSAY] - {bloom}", q_html,
                    embedded_files, points, gf_html, cdata_slots,
                )
                ET.SubElement(essay_node, "responseformat").text = "editor"
                ET.SubElement(essay_node, "responserequired").text = "1"
                ET.SubElement(essay_node, "responsefieldlines").text = "15"
                ET.SubElement(essay_node, "attachments").text = "0"

                sample_ans = cls._clean_preserve_latex(q.get("sampleAnswer") or q.get("sample_answer") or "")
                rubric = q.get("essayRubric") or q.get("essay_rubric") or []
                grader_parts: List[str] = []
                if sample_ans:
                    grader_parts.append(f"<p><strong>Đáp án mẫu:</strong><br/>{html.escape(sample_ans).replace(chr(10), '<br/>')}</p>")
                if isinstance(rubric, list) and rubric:
                    rows = "".join([
                        f"<li>{html.escape(cls._clean_preserve_latex(r.get('step') or ''))} — <strong>{r.get('score', 0)} điểm</strong></li>"
                        for r in rubric
                    ])
                    grader_parts.append(f"<p><strong>Thang điểm chấm (Rubric):</strong></p><ul>{rows}</ul>")
                gi_el = ET.SubElement(essay_node, "graderinfo", format="html")
                ET.SubElement(gi_el, "text").text = _register_cdata_slot("".join(grader_parts), cdata_slots) if grader_parts else ""
                continue

            # SINGLE_CHOICE & MULTIPLE_RESPONSE
            options = cls._parse_options(q)
            c_ids = [str(x) for x in (q.get("correctAnswerIds") or q.get("correct_answer_ids") or []) if x]
            correct_id = str(q.get("correct_answer_id") or q.get("correctAnswerId") or "")
            if q_type == "MULTIPLE_RESPONSE":
                if not c_ids and correct_id:
                    c_ids = [correct_id]
                is_multi = True
                pos_fraction = _moodle_fraction_for_count(len(c_ids))
            else:
                is_multi = False
                pos_fraction = "100"

            mc_node = ET.SubElement(quiz, "question", type="multichoice")
            cls._append_question_common(
                mc_node, f"Câu {idx:02d} - [{q_type}] - {bloom}", q_html,
                embedded_files, points, gf_html, cdata_slots,
            )
            ET.SubElement(mc_node, "single").text = "false" if is_multi else "true"
            ET.SubElement(mc_node, "shuffleanswers").text = "true"
            ET.SubElement(mc_node, "answernumbering").text = "abc"
            ET.SubElement(mc_node, "showstandardinstruction").text = "0"

            for opt in options:
                opt_id = str(opt.get("id") or "")
                is_corr = (opt_id in c_ids) if is_multi else (opt_id == correct_id)
                frac = pos_fraction if is_corr else "0"
                opt_text = html.escape(cls._clean_preserve_latex(opt.get("text") or "")).replace("\n", "<br/>")
                ans_el = ET.SubElement(mc_node, "answer", fraction=frac, format="html")
                ET.SubElement(ans_el, "text").text = _register_cdata_slot(f"<p>{opt_text}</p>", cdata_slots)
                fb_el = ET.SubElement(ans_el, "feedback", format="html")
                fb_msg = ("Correct!" if is_en else "Chính xác!") if is_corr else ("Incorrect." if is_en else "Chưa chính xác.")
                ET.SubElement(fb_el, "text").text = _register_cdata_slot(f"<p>{fb_msg}</p>", cdata_slots)

        return _serialize_quiz_xml(quiz, cdata_slots)
