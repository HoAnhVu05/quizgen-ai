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


_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_INLINE_LATEX_RE = re.compile(
    r"(\$\$[\s\S]*?\$\$|\\\$)|(?<!\\)\$(?!\$)(?!\s)([^$\n]+?)(?<!\s)(?<!\\)\$(?!\$)"
)


def _strip_xml_ctrl(text: Any) -> str:
    return _XML_CTRL_RE.sub("", "" if text is None else str(text))


def _normalize_latex_for_moodle(text: str) -> str:
    """Convert inline $...$ delimiters to \\(...\\) for Moodle MathJax while preserving $$...$$ and \\$."""
    def _replace(match: re.Match) -> str:
        preserved = match.group(1)
        return preserved if preserved is not None else f"\\({match.group(2)}\\)"
    return _INLINE_LATEX_RE.sub(_replace, text)


def _register_cdata_slot(raw_html: str, cdata_slots: List[Tuple[str, str]]) -> str:
    """Register raw HTML and return a pure-ASCII placeholder token replaced after XML escaping."""
    safe = _strip_xml_ctrl(raw_html).replace("]]>", "]]]]><![CDATA[>")
    token = f"__QUIZGEN_CDATA_SLOT_{len(cdata_slots)}__"
    cdata_slots.append((token, safe))
    return token


def _serialize_quiz_xml(quiz_el: ET.Element, cdata_slots: List[Tuple[str, str]]) -> str:
    rough = _strip_xml_ctrl(ET.tostring(quiz_el, encoding="utf-8").decode("utf-8"))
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
        repaired = repair_latex_control_chars(_strip_xml_ctrl(text)).strip()
        return _normalize_latex_for_moodle(repaired)

    @staticmethod
    def _resolve_media_file(img_source: Any) -> Optional[Tuple[str, str]]:
        if not img_source:
            return None
        if isinstance(img_source, str):
            low = img_source.strip().lower()
            if low.startswith("data:") and not re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,", low):
                return None
        try:
            from .word_exporter import WordExamExporter
            res = WordExamExporter._resolve_image_stream(img_source)
            raw = res[0].getvalue() if res else None
        except Exception:
            raw = None
        if not raw:
            return None
        ext = "jpg" if raw[:3] == b"\xff\xd8\xff" else "png"
        digest = hashlib.sha256(raw).hexdigest()[:12]
        return f"img_{digest}.{ext}", base64.b64encode(raw).decode("ascii")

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
    def _append_variant_to_quiz(
        cls, quiz: ET.Element, cdata_slots: List[Tuple[str, str]], *,
        title: str, questions: List[Dict[str, Any]], exam_standard: Optional[str] = None,
        exam_language: Optional[str] = None, include_explanation: bool = True,
        true_false_mode: str = "cloze", category_name: Optional[str] = None,
        include_category: bool = True,
    ) -> None:
        exam_lang = detect_exam_language(questions, title, title, explicit_lang=exam_language)
        is_en = exam_lang == "en"
        _, _, ordered_qs, _, _ = partition_exam_questions(questions, exam_standard)
        if include_category:
            cat_label = _strip_xml_ctrl(category_name or title or "QuizGen_AI_Export").replace("/", " - ").strip()
            cat_el = ET.SubElement(ET.SubElement(quiz, "question", type="category"), "category")
            ET.SubElement(cat_el, "text").text = f"$course$/top/{cat_label}"

        for idx, q in enumerate(ordered_qs, 1):
            q_type = get_question_type(q)
            bloom = cls._clean_preserve_latex(q.get("bloom_level") or q.get("bloomLevel") or "Nhận biết")
            raw_pts = q.get("points")
            try:
                parsed_pts = float(str(raw_pts).replace(",", ".").strip()) if (raw_pts is not None and str(raw_pts).strip() != "") else 1.0
                points = parsed_pts if parsed_pts > 0 else 1.0
            except (ValueError, TypeError):
                points = 1.0

            q_html, embedded_files = cls._build_question_html_and_files(q)
            _, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)
            exp_clean = cls._clean_preserve_latex(full_exp)
            gf_html = f"<p>{html.escape(exp_clean).replace(chr(10), '<br/>')}</p>" if (include_explanation and exp_clean) else ""

            if q_type == "GROUP_PASSAGE":
                options = cls._parse_options(q)
                raw_sa = next((q.get(k) for k in ("shortAnswer", "short_answer") if q.get(k) is not None and str(q.get(k)).strip() != ""), None)
                if not options and raw_sa is None:
                    desc_node = ET.SubElement(quiz, "question", type="description")
                    cls._append_question_common(desc_node, f"Đoạn đọc {idx:02d} - [{bloom}]", q_html, embedded_files, 0.0, gf_html, cdata_slots)
                    continue
                if raw_sa is not None and not options:
                    q_type = "SHORT_ANSWER"
                else:
                    mr_cids = [x for x in (q.get("correctAnswerIds") or q.get("correct_answer_ids") or []) if str(x).strip()]
                    mr_flags = [o for o in options if (o.get("isCorrect") or o.get("is_correct"))]
                    q_type = "MULTIPLE_RESPONSE" if (len(mr_cids) > 1 or len(mr_flags) > 1) else "SINGLE_CHOICE"

            if q_type == "TRUE_FALSE_GROUP":
                stmts = q.get("statements") or []
                if not stmts:
                    q_type = "SINGLE_CHOICE" if cls._parse_options(q) else "ESSAY"
                else:
                    true_lbl, false_lbl = ("True", "False") if is_en else ("Đúng", "Sai")
                    if true_false_mode == "split":
                        for s_idx, st in enumerate(stmts):
                            s_label = _strip_xml_ctrl(st.get("label") or chr(97 + s_idx))
                            s_text = html.escape(cls._clean_preserve_latex(st.get("text") or "")).replace("\n", "<br/>")
                            is_corr = bool(st.get("isCorrect") if "isCorrect" in st else st.get("is_correct"))
                            s_exp = cls._clean_preserve_latex(st.get("explanation") or exp_clean)
                            s_gf = f"<p>{html.escape(s_exp)}</p>" if (include_explanation and s_exp) else ""
                            tf_node = ET.SubElement(quiz, "question", type="truefalse")
                            cls._append_question_common(
                                tf_node, f"Câu {idx:02d}{s_label} - [TRUE_FALSE] - {bloom}",
                                f"{q_html}<p><strong>{html.escape(s_label)})</strong> {s_text}</p>",
                                embedded_files, round(points / max(len(stmts), 1), 4), s_gf, cdata_slots,
                            )
                            t_ans = ET.SubElement(tf_node, "answer", fraction="100" if is_corr else "0", format="moodle_auto_format")
                            ET.SubElement(t_ans, "text").text = "true"
                            f_ans = ET.SubElement(tf_node, "answer", fraction="0" if is_corr else "100", format="moodle_auto_format")
                            ET.SubElement(f_ans, "text").text = "false"
                            if s_exp and include_explanation:
                                ET.SubElement(ET.SubElement(t_ans, "feedback", format="html"), "text").text = _register_cdata_slot(f"<p>{true_lbl}</p>", cdata_slots)
                                ET.SubElement(ET.SubElement(f_ans, "feedback", format="html"), "text").text = _register_cdata_slot(f"<p>{false_lbl}</p>", cdata_slots)
                        continue
                    stmt_blocks = []
                    for s_idx, st in enumerate(stmts):
                        s_label = html.escape(_strip_xml_ctrl(st.get("label") or chr(97 + s_idx)))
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
                cls._append_question_common(sa_node, f"Câu {idx:02d} - [SHORT_ANSWER] - {bloom}", q_html, embedded_files, points, gf_html, cdata_slots)
                ET.SubElement(sa_node, "usecase").text = "0"
                raw_val = next((q.get(k) for k in ("shortAnswer", "short_answer", "sampleAnswer") if q.get(k) is not None and (isinstance(q.get(k), list) or str(q.get(k)).strip() != "")), None)
                if isinstance(raw_val, list):
                    ans_candidates = [cls._clean_preserve_latex(x) for x in raw_val if cls._clean_preserve_latex(x)]
                elif raw_val is not None:
                    ans_candidates = [a.strip() for a in cls._clean_preserve_latex(raw_val).split(";") if a.strip()]
                else:
                    ans_candidates = []
                for ans_val in (ans_candidates or ["*"]):
                    ans_el = ET.SubElement(sa_node, "answer", fraction="100", format="moodle_auto_format")
                    ET.SubElement(ans_el, "text").text = ans_val
                continue

            if q_type == "MATCHING":
                match_node = ET.SubElement(quiz, "question", type="matching")
                cls._append_question_common(match_node, f"Câu {idx:02d} - [MATCHING] - {bloom}", q_html, embedded_files, points, gf_html, cdata_slots)
                ET.SubElement(match_node, "shuffleanswers").text = "true"
                for p in (q.get("matchingPairs") or q.get("matching_pairs") or []):
                    left_t = html.escape(cls._clean_preserve_latex(p.get("leftText") or p.get("left_text") or "")).replace("\n", "<br/>")
                    right_t = cls._clean_preserve_latex(p.get("rightText") or p.get("right_text") or "")
                    subq = ET.SubElement(match_node, "subquestion", format="html")
                    ET.SubElement(subq, "text").text = _register_cdata_slot(f"<p>{left_t}</p>", cdata_slots)
                    ET.SubElement(ET.SubElement(subq, "answer"), "text").text = right_t
                continue

            if q_type == "ESSAY":
                essay_node = ET.SubElement(quiz, "question", type="essay")
                cls._append_question_common(essay_node, f"Câu {idx:02d} - [ESSAY] - {bloom}", q_html, embedded_files, points, gf_html, cdata_slots)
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
                    rows = "".join(f"<li>{html.escape(cls._clean_preserve_latex(r.get('step') or ''))} — <strong>{r.get('score', 0)} điểm</strong></li>" for r in rubric)
                    grader_parts.append(f"<p><strong>Thang điểm chấm (Rubric):</strong></p><ul>{rows}</ul>")
                ET.SubElement(ET.SubElement(essay_node, "graderinfo", format="html"), "text").text = _register_cdata_slot("".join(grader_parts), cdata_slots) if grader_parts else ""
                continue

            # SINGLE_CHOICE & MULTIPLE_RESPONSE
            options = cls._parse_options(q)
            c_ids_lower = {str(x).strip().lower() for x in (q.get("correctAnswerIds") or q.get("correct_answer_ids") or []) if str(x).strip()}
            correct_id = str(q.get("correct_answer_id") or q.get("correctAnswerId") or "").strip()
            is_multi = q_type == "MULTIPLE_RESPONSE"
            if is_multi and not c_ids_lower and correct_id:
                c_ids_lower.add(correct_id.lower())
            opt_flags: List[bool] = []
            for opt in options:
                opt_id, opt_lbl = str(opt.get("id") or "").strip(), str(opt.get("label") or "").strip()
                flag_val = bool(opt.get("isCorrect") if "isCorrect" in opt else opt.get("is_correct"))
                if is_multi:
                    opt_flags.append((bool(opt_id) and opt_id.lower() in c_ids_lower) or (bool(opt_lbl) and opt_lbl.lower() in c_ids_lower) or (not c_ids_lower and flag_val))
                else:
                    opt_flags.append((bool(correct_id) and (opt_id.lower() == correct_id.lower() or opt_lbl.lower() == correct_id.lower())) or (not correct_id and flag_val))
            correct_cnt = sum(1 for f in opt_flags if f)
            wrong_cnt = len(opt_flags) - correct_cnt
            pos_fraction = _moodle_fraction_for_count(correct_cnt) if (is_multi and correct_cnt > 0) else ("100" if not is_multi else "0")
            neg_fraction = f"-{_moodle_fraction_for_count(wrong_cnt)}" if (is_multi and correct_cnt > 0 and wrong_cnt > 0) else "0"

            mc_node = ET.SubElement(quiz, "question", type="multichoice")
            cls._append_question_common(mc_node, f"Câu {idx:02d} - [{q_type}] - {bloom}", q_html, embedded_files, points, gf_html, cdata_slots)
            ET.SubElement(mc_node, "single").text = "false" if is_multi else "true"
            ET.SubElement(mc_node, "shuffleanswers").text = "true"
            ET.SubElement(mc_node, "answernumbering").text = "abc"
            ET.SubElement(mc_node, "showstandardinstruction").text = "0"
            for opt, is_corr in zip(options, opt_flags):
                frac = pos_fraction if is_corr else neg_fraction
                opt_text = html.escape(cls._clean_preserve_latex(opt.get("text") or "")).replace("\n", "<br/>")
                ans_el = ET.SubElement(mc_node, "answer", fraction=frac, format="html")
                ET.SubElement(ans_el, "text").text = _register_cdata_slot(f"<p>{opt_text}</p>", cdata_slots)
                fb_msg = ("Correct!" if is_en else "Chính xác!") if is_corr else ("Incorrect." if is_en else "Chưa chính xác.")
                ET.SubElement(ET.SubElement(ans_el, "feedback", format="html"), "text").text = _register_cdata_slot(f"<p>{fb_msg}</p>", cdata_slots)

    @classmethod
    def export_moodle_xml(
        cls, title: str, questions: List[Dict[str, Any]],
        exam_standard: Optional[str] = None, exam_language: Optional[str] = None,
        include_explanation: bool = True, true_false_mode: str = "cloze",
        category_name: Optional[str] = None, include_category: bool = True,
    ) -> str:
        """Xuất bộ câu hỏi sang chuỗi Moodle Question XML UTF-8 hợp lệ 100%."""
        quiz, cdata_slots = ET.Element("quiz"), []
        cls._append_variant_to_quiz(
            quiz, cdata_slots, title=title, questions=questions, exam_standard=exam_standard,
            exam_language=exam_language, include_explanation=include_explanation,
            true_false_mode=true_false_mode, category_name=category_name, include_category=include_category,
        )
        return _serialize_quiz_xml(quiz, cdata_slots)

    @classmethod
    def export_multi_variant_moodle_xml(
        cls, variants: List[Dict[str, Any]], *, exam_title: str, subject_name: str,
        exam_standard: Optional[str] = None, exam_language: Optional[str] = None,
        include_explanation: bool = True, true_false_mode: str = "cloze",
    ) -> str:
        """Gộp nhiều mã đề vào 1 tệp Moodle XML duy nhất với category riêng cho từng mã đề."""
        quiz, cdata_slots = ET.Element("quiz"), []
        for variant in variants:
            v_code = str(variant.get("examCode") or "101")
            cls._append_variant_to_quiz(
                quiz, cdata_slots, title=f"{exam_title} - Mã đề {v_code}",
                questions=variant.get("questions") or [], exam_standard=exam_standard,
                exam_language=exam_language, include_explanation=include_explanation,
                true_false_mode=true_false_mode, category_name=f"{subject_name} - MaDe {v_code}",
                include_category=True,
            )
        return _serialize_quiz_xml(quiz, cdata_slots)
