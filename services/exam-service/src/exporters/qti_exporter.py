import io
import json
import re
import uuid
import zipfile
import html
import hashlib
from typing import List, Dict, Any, Optional, Tuple
from .blueprint_helpers import (
    get_question_type,
    resolve_answer_key_and_explanation,
    resolve_answer_mode,
    partition_exam_questions,
    get_part_aware_question_number,
    clean_latex_to_text,
    repair_latex_control_chars,
    detect_exam_language,
)
from .moodle_xml_exporter import MoodleXMLExporter
from .word_exporter import WordExamExporter

_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class QTIExporter:
    """
    Sinh tài liệu XML và gói IMS QTI 2.1 Content Package (.zip)
    Tương thích trực tiếp với Canvas LMS, Moodle, Blackboard, D2L Brightspace.
    Hỗ trợ đủ 7 dạng: Trắc nghiệm đơn, Nhiều đáp án, Đúng/Sai 4 ý, Bài đọc/Cloze, Trả lời ngắn, Ghép đôi, Tự luận.
    """

    @staticmethod
    def _clean_text(text: Any) -> str:
        raw = "" if text is None else str(text)
        return clean_latex_to_text(repair_latex_control_chars(_XML_CTRL_RE.sub("", raw)))

    @staticmethod
    def _bundle_media(
        img_source: Any,
        media_store: Dict[str, bytes],
        item_media_refs: Optional[List[str]] = None,
    ) -> Optional[str]:
        if not img_source:
            return None
        res = WordExamExporter._resolve_image_stream(img_source)
        if not res:
            return None
        raw = res[0].getvalue()
        if not raw:
            return None
        ext = "jpg" if raw[:3] == b"\xff\xd8\xff" else "png"
        digest = hashlib.sha256(raw).hexdigest()[:12]
        filename = f"img_{digest}.{ext}"
        rel_href = f"items/media/{filename}"
        media_store[rel_href] = raw
        if item_media_refs is not None and rel_href not in item_media_refs:
            item_media_refs.append(rel_href)
        return f"media/{filename}"

    @classmethod
    def _build_question_html(
        cls,
        q: Dict[str, Any],
        media_store: Optional[Dict[str, bytes]] = None,
        item_media_refs: Optional[List[str]] = None,
    ) -> str:
        parts: List[str] = []
        passage_data = q.get("passageData") or q.get("passage_data")
        if isinstance(passage_data, dict) and passage_data.get("content"):
            p_title = html.escape(cls._clean_text(passage_data.get("title") or "Bài đọc dùng chung"))
            p_content = html.escape(cls._clean_text(passage_data.get("content") or "")).replace("\n", "<br/>")
            p_img_html = ""
            p_img_ref = passage_data.get("imageUrl") or passage_data.get("image_url")
            if p_img_ref and media_store is not None:
                m_src = cls._bundle_media(p_img_ref, media_store, item_media_refs)
                if m_src:
                    p_img_html = f'<p><img src="{html.escape(m_src)}" alt="passage-diagram" style="max-width:100%;height:auto;"/></p>'
            parts.append(f"<div><strong>{p_title}</strong><p>{p_content}</p>{p_img_html}</div>")

        q_content = html.escape(cls._clean_text(q.get("question") or q.get("question_text") or "")).replace("\n", "<br/>")
        parts.append(f"<p>{q_content}</p>")

        q_img_ref = (
            q.get("imageUrl") or q.get("image_url") or q.get("imagePath") or q.get("image_path")
            or q.get("diagramUrl") or q.get("diagram_url") or q.get("image")
        )
        if q_img_ref and media_store is not None:
            q_m_src = cls._bundle_media(q_img_ref, media_store, item_media_refs)
            if q_m_src:
                cap = html.escape(cls._clean_text(q.get("imageCaption") or q.get("image_caption") or "figure"))
                parts.append(f'<p><img src="{html.escape(q_m_src)}" alt="{cap}" style="max-width:100%;height:auto;"/></p>')
        return "".join(parts)

    @staticmethod
    def export_canvas_moodle_xml(
        title: str,
        questions: List[Dict[str, Any]],
        exam_standard: Optional[str] = None,
        exam_language: Optional[str] = None,
        include_answer_key: bool = True,
        include_explanation: bool = True,
    ) -> str:
        """Ủy quyền sang MoodleXMLExporter chuẩn (Cloze Đ/S, CDATA, phân số 33.33333, ảnh nhúng)."""
        return MoodleXMLExporter.export_moodle_xml(
            title=title,
            questions=questions,
            exam_standard=exam_standard,
            exam_language=exam_language,
            include_explanation=bool(include_answer_key and include_explanation),
            true_false_mode="cloze",
        )

    @classmethod
    def export_qti21_package_zip(
        cls,
        title: str,
        questions: List[Dict[str, Any]],
        exam_standard: Optional[str] = None,
        part_numbering_mode: str = "restart",
        exam_language: Optional[str] = None,
        include_answer_key: bool = True,
        include_explanation: bool = True,
    ) -> bytes:
        """
        Đóng gói bộ chuẩn khảo thí IMS QTI 2.1 Content Package (.zip) hỗ trợ cả 7 dạng câu hỏi,
        phân tách Phần I/II đồng bộ với Preview Bước 4 và đính kèm media hình ảnh.
        """
        pkg_id = uuid.uuid4().hex[:12]
        safe_title = html.escape(_XML_CTRL_RE.sub("", str(title or "De_Thi_QTI21")))
        exam_lang = detect_exam_language(questions, title, title, explicit_lang=exam_language)
        is_en = exam_lang == "en"
        omr_qs, _, ordered_qs, has_mixed_parts, _ = partition_exam_questions(questions, exam_standard)
        omr_count = len(omr_qs)

        zip_buffer = io.BytesIO()
        media_store: Dict[str, bytes] = {}
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            item_files: List[Tuple[str, str, List[str]]] = []
            part_i_refs: List[str] = []
            part_ii_refs: List[str] = []

            for idx, q in enumerate(ordered_qs, 1):
                q_type = get_question_type(q)
                q_mode = resolve_answer_mode(q, exam_standard)
                is_written = q_mode == "WRITTEN"
                display_num = get_part_aware_question_number(idx, omr_count, is_written, part_numbering_mode)

                item_id = f"item_{idx:03d}_{uuid.uuid4().hex[:6]}"
                file_rel_path = f"items/{item_id}.xml"
                item_media: List[str] = []
                q_html = cls._build_question_html(q, media_store=media_store, item_media_refs=item_media)
                item_files.append((item_id, file_rel_path, item_media))
                ref_xml = f'<assessmentItemRef identifier="ref_{item_id}" href="{file_rel_path}"/>'
                if is_written:
                    part_ii_refs.append(ref_xml)
                else:
                    part_i_refs.append(ref_xml)

                _, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)
                explanation = html.escape(cls._clean_text(full_exp)) if (include_answer_key and include_explanation) else ""

                if q_type == "SHORT_ANSWER":
                    raw_sa = next((q.get(k) for k in ("shortAnswer", "short_answer") if q.get(k) is not None and (isinstance(q.get(k), list) or str(q.get(k)).strip() != "")), None)
                    if isinstance(raw_sa, list):
                        sa_clean = next((cls._clean_text(x) for x in raw_sa if cls._clean_text(x)), "")
                    else:
                        sa_clean = cls._clean_text(raw_sa) if raw_sa is not None else ""
                    ans_val = html.escape(sa_clean)
                    resp_decl = f'<responseDeclaration identifier="RESPONSE" cardinality="single" baseType="string"><correctResponse><value>{ans_val}</value></correctResponse></responseDeclaration>'
                    prompt_lbl = "Enter your answer:" if is_en else "Nhập câu trả lời:"
                    body_interaction = f'<p>{prompt_lbl} <textEntryInteraction responseIdentifier="RESPONSE" expectedLength="20"/></p>'
                    rp_block = '<responseProcessing template="http://www.imsglobal.org/question/qti_v2p1/rptemplates/match_correct"/>'
                elif q_type == "ESSAY":
                    resp_decl = '<responseDeclaration identifier="RESPONSE" cardinality="single" baseType="string"/>'
                    body_interaction = '<extendedTextInteraction responseIdentifier="RESPONSE" expectedLines="8"/>'
                    rp_block = ""
                elif q_type == "MATCHING":
                    pairs = q.get("matchingPairs") or q.get("matching_pairs") or []
                    corr_vals = []
                    left_choices = []
                    right_choices = []
                    for p_i, p in enumerate(pairs):
                        lid = f"L{p_i + 1}"
                        rid = f"R{p_i + 1}"
                        corr_vals.append(f"<value>{lid} {rid}</value>")
                        left_choices.append(f'<simpleAssociableChoice identifier="{lid}" matchMax="1">{html.escape(cls._clean_text(p.get("leftText") or ""))}</simpleAssociableChoice>')
                        right_choices.append(f'<simpleAssociableChoice identifier="{rid}" matchMax="1">{html.escape(cls._clean_text(p.get("rightText") or ""))}</simpleAssociableChoice>')
                    resp_decl = f'<responseDeclaration identifier="RESPONSE" cardinality="multiple" baseType="directedPair"><correctResponse>{"".join(corr_vals)}</correctResponse></responseDeclaration>'
                    body_interaction = f'<matchInteraction responseIdentifier="RESPONSE" shuffle="true" maxAssociations="{max(len(pairs), 1)}"><simpleMatchSet>{"".join(left_choices)}</simpleMatchSet><simpleMatchSet>{"".join(right_choices)}</simpleMatchSet></matchInteraction>'
                    rp_block = '<responseProcessing template="http://www.imsglobal.org/question/qti_v2p1/rptemplates/match_correct"/>'
                elif q_type == "TRUE_FALSE_GROUP":
                    stmts = q.get("statements") or []
                    # Đợt C3: Tuyệt đối KHÔNG lộ nhãn [Đúng]/[Sai] trong đề thi học sinh (itemBody)
                    stmt_list = "<br/>".join([f"{html.escape(str(s.get('label', '')))}) {html.escape(cls._clean_text(s.get('text', '')))}" for s in stmts])
                    resp_decl = '<responseDeclaration identifier="RESPONSE" cardinality="single" baseType="string"/>'
                    body_interaction = f'<div class="statements"><p>{stmt_list}</p></div><extendedTextInteraction responseIdentifier="RESPONSE" expectedLines="2"/>'
                    rp_block = ""
                else:
                    options = q.get("options", [])
                    if isinstance(options, str):
                        try:
                            options = json.loads(options)
                        except Exception:
                            options = []
                    c_ids = [str(x).strip() for x in (q.get("correctAnswerIds") or q.get("correct_answer_ids") or []) if str(x).strip()]
                    if q_type == "MULTIPLE_RESPONSE" and not c_ids:
                        c_ids = [str(o.get("id")).strip() for o in options if (o.get("isCorrect") or o.get("is_correct")) and o.get("id")]
                    correct_id = str(q.get("correct_answer_id") or q.get("correctAnswerId") or "").strip()
                    is_multi = q_type == "MULTIPLE_RESPONSE" and len(c_ids) > 1
                    if is_multi:
                        corr_tags = "".join([f"<value>{html.escape(str(cid))}</value>" for cid in c_ids])
                        resp_decl = f'<responseDeclaration identifier="RESPONSE" cardinality="multiple" baseType="identifier"><correctResponse>{corr_tags}</correctResponse></responseDeclaration>'
                        max_choices = str(len(options) or 4)
                    else:
                        matched_opt = None
                        if correct_id:
                            cid_low = correct_id.lower()
                            matched_opt = next(
                                (o for o in options if str(o.get("id") or "").strip().lower() == cid_low or str(o.get("label") or "").strip().lower() == cid_low),
                                None,
                            )
                        if matched_opt is None:
                            matched_opt = next((o for o in options if (o.get("isCorrect") or o.get("is_correct"))), None)
                        correct_ident = matched_opt.get("id", "opt-a") if matched_opt else (options[0].get("id", "opt-a") if options else "opt-a")
                        resp_decl = f'<responseDeclaration identifier="RESPONSE" cardinality="single" baseType="identifier"><correctResponse><value>{html.escape(str(correct_ident))}</value></correctResponse></responseDeclaration>'
                        max_choices = "1"
                    choices_xml = [
                        f'<simpleChoice identifier="{html.escape(str(o.get("id", f"opt-{i}")))}"><strong>{html.escape(str(o.get("label", "")))}.</strong> {html.escape(cls._clean_text(o.get("text", "")))}</simpleChoice>'
                        for i, o in enumerate(options)
                    ]
                    body_interaction = f'<choiceInteraction responseIdentifier="RESPONSE" shuffle="true" maxChoices="{max_choices}">{" ".join(choices_xml)}</choiceInteraction>'
                    rp_block = '<responseProcessing template="http://www.imsglobal.org/question/qti_v2p1/rptemplates/match_correct"/>'

                feedback_outcome = ""
                feedback_block = ""
                if include_answer_key and explanation:
                    feedback_outcome = '\n    <outcomeDeclaration identifier="FEEDBACK" cardinality="single" baseType="identifier"/>'
                    feedback_block = f"""
    <modalFeedback outcomeIdentifier="FEEDBACK" identifier="general_feedback" showHide="show">
        <p>{explanation}</p>
    </modalFeedback>"""

                item_title_lbl = f"Question {display_num:02d}" if is_en else f"Câu {display_num:02d}"
                item_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<assessmentItem xmlns="http://www.imsglobal.org/xsd/imsqti_v2p1"
                xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
                xsi:schemaLocation="http://www.imsglobal.org/xsd/imsqti_v2p1 http://www.imsglobal.org/xsd/qti/qtiv2p1/imsqti_v2p1.xsd"
                identifier="{item_id}"
                title="{item_title_lbl}"
                adaptive="false"
                timeDependent="false">
    {resp_decl}
    <outcomeDeclaration identifier="SCORE" cardinality="single" baseType="float">
        <defaultValue><value>0</value></defaultValue>
    </outcomeDeclaration>{feedback_outcome}
    <itemBody>
        <div class="qtext">{q_html}</div>
        {body_interaction}
    </itemBody>
    {rp_block}{feedback_block}
</assessmentItem>"""
                zf.writestr(file_rel_path, item_xml.strip().encode("utf-8"))

            for rel_media_path, raw_bytes in media_store.items():
                zf.writestr(rel_media_path, raw_bytes)

            sec_blocks = []
            if part_i_refs:
                s1_title = "PART I: OBJECTIVE MULTIPLE CHOICE" if is_en else "PHẦN I: TRẮC NGHIỆM KHÁCH QUAN"
                sec_blocks.append(f'<assessmentSection identifier="section_part1" title="{s1_title}" visible="true">\n        ' + "\n        ".join(part_i_refs) + "\n        </assessmentSection>")
            if part_ii_refs:
                s2_title = "PART II: WRITTEN &amp; CONSTRUCTED RESPONSE" if is_en else "PHẦN II: TỰ LUẬN &amp; LÀM TRÊN GIẤY"
                sec_blocks.append(f'<assessmentSection identifier="section_part2" title="{s2_title}" visible="true">\n        ' + "\n        ".join(part_ii_refs) + "\n        </assessmentSection>")
            if not sec_blocks:
                sec_blocks.append('<assessmentSection identifier="section_01" title="Đề thi QuizGen AI" visible="true"/>')

            sections_str = "\n        ".join(sec_blocks)
            assessment_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<assessmentTest xmlns="http://www.imsglobal.org/xsd/imsqti_v2p1"
                xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
                xsi:schemaLocation="http://www.imsglobal.org/xsd/imsqti_v2p1 http://www.imsglobal.org/xsd/qti/qtiv2p1/imsqti_v2p1.xsd"
                identifier="TEST_{pkg_id}"
                title="{safe_title}">
    <testPart identifier="part_01" navigationMode="nonlinear" submissionMode="individual">
        {sections_str}
    </testPart>
</assessmentTest>"""
            zf.writestr("assessment.xml", assessment_xml.strip().encode("utf-8"))

            all_files = [path for _, path, _ in item_files] + list(media_store.keys())
            file_entries = "\n        ".join([f'<file href="{path}"/>' for path in all_files])
            item_resource_entries = "\n    ".join([
                f'<resource identifier="res_{iid}" type="imsqti_item_xmlv2p1" href="{path}">'
                + f'<file href="{path}"/>'
                + "".join(f'<file href="{m_href}"/>' for m_href in m_refs)
                + "</resource>"
                for iid, path, m_refs in item_files
            ])

            manifest_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<manifest xmlns="http://www.imsglobal.org/xsd/imscp_v1p1"
          xmlns:imsqti="http://www.imsglobal.org/xsd/imsqti_v2p1"
          identifier="MANIFEST_{pkg_id}">
    <metadata>
        <schema>IMS Content</schema>
        <schemaversion>1.2</schemaversion>
    </metadata>
    <organizations/>
    <resources>
        <resource identifier="res_test_{pkg_id}" type="imsqti_test_xmlv2p1" href="assessment.xml">
            <file href="assessment.xml"/>
            {file_entries}
        </resource>
        {item_resource_entries}
        <resource identifier="res_moodle_xml" type="associatedcontent/xml" href="moodle_canvas_quiz.xml">
            <file href="moodle_canvas_quiz.xml"/>
        </resource>
    </resources>
</manifest>"""
            zf.writestr("imsmanifest.xml", manifest_xml.strip().encode("utf-8"))

            moodle_xml_str = cls.export_canvas_moodle_xml(
                title,
                ordered_qs,
                exam_standard=exam_standard,
                exam_language=exam_lang,
                include_answer_key=include_answer_key,
                include_explanation=include_explanation,
            )
            zf.writestr("moodle_canvas_quiz.xml", moodle_xml_str.encode("utf-8"))

        zip_buffer.seek(0)
        return zip_buffer.getvalue()
