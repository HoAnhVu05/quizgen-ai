import base64, html, os, re, shutil, subprocess, tempfile, threading
from pathlib import Path
from typing import Any, Dict, List, Optional
from .blueprint_helpers import (
    compute_section_aware_numbers, detect_exam_language, extract_matching_display,
    format_tf_option_text_for_lang, get_question_type, normalize_section_header,
    partition_exam_questions, repair_latex_control_chars, resolve_answer_key_and_explanation,
    resolve_answer_mode, resolve_essay_line_config, resolve_image_layout,
    resolve_image_offset, resolve_section_title,
)
from .media_security import sanitize_raster_data_uri

# Đảm bảo tối đa 1 tiến trình Chromium chạy đồng thời để an toàn dưới giới hạn RAM container
_CHROMIUM_RENDER_SEM = threading.Semaphore(1)

_STATIC_KATEX_DIR = Path(__file__).resolve().parent.parent / "static" / "katex"


def find_chromium_binary() -> Optional[str]:
    env_bin = (os.getenv("CHROMIUM_PATH") or os.getenv("CHROME_BIN") or "").strip()
    if env_bin and os.path.exists(env_bin):
        return env_bin
    for candidate in ("chromium", "chromium-browser", "google-chrome", "chrome"):
        found = shutil.which(candidate)
        if found:
            return found
    for abs_path in (
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
    ):
        if os.path.exists(abs_path):
            return abs_path
    return None


def _resolve_image_data_uri(img_source: Any, resolve_stream_fn) -> Optional[str]:
    if not img_source:
        return None
    src_str = str(img_source).strip()
    if src_str.startswith("data:image/"):
        return sanitize_raster_data_uri(src_str)
    res = resolve_stream_fn(src_str)
    if not res:
        return None
    stream = res[0]
    raw = stream.getvalue()
    if not raw:
        return None
    b64 = base64.b64encode(raw).decode("ascii")
    mime = "image/jpeg" if raw[:3] == b"\xff\xd8\xff" else "image/png"
    return f"data:{mime};base64,{b64}"


def _esc_text(text: Any) -> str:
    return html.escape(repair_latex_control_chars(str(text or "")), quote=True)


_MATH_BLOCK_RE = re.compile(r"(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?:\\\$|[^$\n])+\$)")


def _format_prose_html(text: Any) -> str:
    raw = repair_latex_control_chars(str(text or ""))
    parts = _MATH_BLOCK_RE.split(raw)
    return "".join(html.escape(p, quote=True) if i % 2 else html.escape(p, quote=True).replace("\n", "<br/>") for i, p in enumerate(parts))


def _load_katex_head_tags() -> str:
    css_path = _STATIC_KATEX_DIR / "katex.min.css"
    js_path = _STATIC_KATEX_DIR / "katex.min.js"
    ar_path = _STATIC_KATEX_DIR / "auto-render.min.js"
    if not (css_path.exists() and js_path.exists() and ar_path.exists()):
        return ""
    css_text = css_path.read_text(encoding="utf-8", errors="ignore")
    js_text = js_path.read_text(encoding="utf-8", errors="ignore")
    ar_text = ar_path.read_text(encoding="utf-8", errors="ignore")
    return (
        f"<style>{css_text}</style>\n"
        f"<script>{js_text}</script>\n"
        f"<script>{ar_text}</script>\n"
    )


def build_variant_body_html(
    *,
    exam_title: str,
    subject: str,
    exam_code: str,
    questions: List[Dict[str, Any]],
    university: str,
    faculty: str,
    duration_minutes: int,
    include_answer_key: bool,
    include_explanation: bool,
    exam_standard: Optional[str],
    part_numbering_mode: str,
    exam_language: Optional[str],
    resolve_stream_fn,
    paper_meta: Optional[Dict[str, Any]] = None,
) -> str:
    meta = paper_meta if isinstance(paper_meta, dict) else {}
    preserve_order = bool(meta.get("customSectionOrder") or meta.get("custom_section_order"))
    show_points = bool(meta.get("showPoints") or meta.get("show_points"))
    exam_lang = detect_exam_language(questions, subject, exam_title, explicit_lang=exam_language)
    is_en = exam_lang == "en"

    omr_qs, _, ordered_qs, has_mixed_parts, has_omr_2025 = partition_exam_questions(
        questions, exam_standard, preserve_order=preserve_order
    )
    omr_count = len(omr_qs)
    custom_stu_name = str(meta.get("studentNameLabel") or "").strip()
    custom_stu_id = str(meta.get("studentIdLabel") or "").strip()
    custom_code_lbl = str(meta.get("codeLabel") or "").strip()
    custom_footer = str(meta.get("footerNote") or "").strip()
    custom_p1 = str(meta.get("part1Title") or "").strip()
    custom_p2 = str(meta.get("part2Title") or "").strip()
    separate_sheets = bool(meta.get("separatePartSheets") or meta.get("separate_part_sheets"))

    if is_en:
        header_right_title = "STANDARDIZED MULTI-PART EXAM" if has_mixed_parts else "EXAMINATION PAPER"
        subj_html = f'Subject: <strong>{_esc_text(subject or "Untitled Subject")}</strong>'
        dur_html = f'Time allowed: <strong>{duration_minutes} minutes</strong> (Excluding distribution time)'
        s_name = _esc_text(custom_stu_name or "Student Name:")
        s_id = _esc_text(custom_stu_id or "Student ID:")
        student_row_left = f"{s_name} .......................................................... &nbsp;&nbsp; {s_id} .........................."
        code_box = f"{_esc_text(custom_code_lbl or 'TEST CODE:')} {_esc_text(exam_code)}"
        end_part_i_note = "— END OF PART I (OBJECTIVE MULTIPLE CHOICE SHEET) —"
        end_note = custom_footer or "— END OF EXAM (No reference materials permitted) —"
    else:
        header_right_title = "ĐỀ THI ĐA PHẦN CHUẨN HÓA" if has_mixed_parts else "ĐỀ THI KẾT THÚC HỌC PHẦN"
        subj_html = f'Học phần: <strong>{_esc_text(subject or "Chưa đặt tên học phần")}</strong>'
        dur_html = f'Thời gian làm bài: <strong>{duration_minutes} phút</strong> (Không kể thời gian phát đề)'
        s_name = _esc_text(custom_stu_name or "Họ và tên sinh viên:")
        s_id = _esc_text(custom_stu_id or "MSSV:")
        student_row_left = f"{s_name} .......................................................... &nbsp;&nbsp; {s_id} .........................."
        code_box = f"{_esc_text(custom_code_lbl or 'MÃ ĐỀ:')} {_esc_text(exam_code)}"
        end_part_i_note = "— HẾT PHẦN I (THÍ SINH NỘP LẠI TỜ ĐỀ & PHIẾU TRẮC NGHIỆM KHI HẾT GIỜ PHẦN I) —"
        end_note = custom_footer or "— HẾT (Sinh viên không được sử dụng tài liệu) —"

    def _build_header_box_html() -> str:
        return f"""
          <div class="exam-header-box">
            <div class="header-top-grid">
              <div class="header-col">
                <div class="univ">{_esc_text(university or "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM").upper()}</div>
                <div class="faculty">{_esc_text(faculty or "KHOA CÔNG NGHỆ THÔNG TIN").upper()}</div>
              </div>
              <div class="header-col">
                <div class="paper-title">{_esc_text((exam_title or header_right_title).upper())}</div>
                <div class="meta-line">{subj_html}</div>
                <div class="meta-sub">{dur_html}</div>
              </div>
            </div>
            <div class="header-bottom-row">
              <div class="student-info">{student_row_left}</div>
              <div class="code-badge">{code_box}</div>
            </div>
          </div>
        """

    blocks: List[str] = [f'<div class="exam-sheet">{_build_header_box_html()}']

    last_passage_id = None
    last_section_title = None
    printed_part_i = False
    printed_part_ii = False
    answer_keys: List[Dict[str, Any]] = []
    section_nums = compute_section_aware_numbers(
        ordered_qs,
        exam_standard=exam_standard,
        has_mixed_parts=has_mixed_parts and not preserve_order,
        exam_lang=exam_lang,
        part_numbering_mode=part_numbering_mode,
    )

    for idx, q in enumerate(ordered_qs, 1):
        q_type = get_question_type(q)
        q_mode = resolve_answer_mode(q, exam_standard)
        is_written = q_mode == "WRITTEN"
        display_num = (
            idx
            if part_numbering_mode == "continuous"
            else section_nums[idx - 1]
        )

        if has_mixed_parts and not preserve_order and not is_written and not printed_part_i:
            printed_part_i = True
            p1_txt = custom_p1 or (
                f"PART I: OBJECTIVE MULTIPLE CHOICE ({'2025 STANDARD' if has_omr_2025 else 'OMR SHEET A–B–C–D'})"
                if is_en
                else f"PHẦN I: TRẮC NGHIỆM KHÁCH QUAN ({'CHUẨN BỘ GD&ĐT 2025' if has_omr_2025 else 'TÔ PHIẾU OMR A–B–C–D'})"
            )
            blocks.append(f'<div class="part-banner part-i">{_esc_text(p1_txt)}</div>')
            last_section_title = None
        elif has_mixed_parts and not preserve_order and is_written and not printed_part_ii:
            printed_part_ii = True
            if separate_sheets and printed_part_i:
                blocks.append(
                    f'<div class="exam-footer">{_esc_text(end_part_i_note)}</div></div>'
                    f'<div class="page-break"></div>'
                    f'<div class="exam-sheet">{_build_header_box_html()}'
                )
            p2_txt = custom_p2 or ("PART II: WRITTEN & CONSTRUCTED RESPONSE" if is_en else "PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY")
            blocks.append(f'<div class="part-banner part-ii">{_esc_text(p2_txt)}</div>')
            last_section_title = None

        raw_sec_title = resolve_section_title(q)
        sec_title = normalize_section_header(raw_sec_title, has_mixed_parts, exam_lang)
        if sec_title and sec_title != last_section_title:
            last_section_title = sec_title
            blocks.append(f'<div class="section-header">{_esc_text(sec_title.upper())}</div>')

        passage_data = q.get("passageData") or q.get("passage_data")
        if isinstance(passage_data, dict) and passage_data.get("content"):
            p_id = passage_data.get("passageId") or passage_data.get("id") or passage_data.get("title") or str(passage_data.get("content") or "")[:80]
            if p_id != last_passage_id:
                last_passage_id = p_id
                p_title = passage_data.get("title") or ("Shared Reading Passage / Context" if is_en else "Bài đọc / Tình huống dùng chung")
                p_img_html = ""
                p_img_uri = _resolve_image_data_uri(passage_data.get("imageUrl") or passage_data.get("image_url"), resolve_stream_fn)
                if p_img_uri:
                    p_img_html = f'<div class="passage-img-wrap"><img src="{html.escape(p_img_uri, quote=True)}" alt="diagram"/></div>'
                blocks.append(
                    f"""
                    <div class="passage-box">
                      <div class="passage-title">{_esc_text(p_title)}</div>
                      <div class="passage-content">{_format_prose_html(passage_data.get("content", ""))}</div>
                      {p_img_html}
                    </div>
                    """
                )

        # Thân câu hỏi + hình ảnh
        raw_q_text = q.get("question") or q.get("question_text") or ""
        q_pts = q.get("points")
        pts_html = ""
        if show_points and q_pts is not None:
            try:
                pts_num = float(str(q_pts).replace(",", ".").strip() or 0)
            except (ValueError, TypeError):
                pts_num = 0.0
            if pts_num > 0:
                pts_lbl = f"({pts_num:g} pts)" if is_en else f"({pts_num:g} điểm)"
                pts_html = f' <span style="font-size:9pt;color:#0f766e;font-weight:700;">{_esc_text(pts_lbl)}</span>'
        q_prefix = f"Question {display_num}:" if is_en else f"Câu {display_num}:"
        q_inner: List[str] = [
            f'<div class="q-stem"><span class="q-num">{_esc_text(q_prefix)}</span>{pts_html} <span>{_format_prose_html(raw_q_text)}</span></div>'
        ]

        img_ref = (
            q.get("imageUrl") or q.get("image_url") or q.get("imagePath") or q.get("image_path")
            or q.get("diagramUrl") or q.get("diagram_url") or q.get("image") or q.get("figureUrl") or q.get("figure_url")
        )
        img_uri = _resolve_image_data_uri(img_ref, resolve_stream_fn)
        if img_uri:
            width_pct, align_str = resolve_image_layout(q)
            offset_pct = resolve_image_offset(q)
            cap = q.get("imageCaption") or q.get("image_caption") or q.get("caption") or ""
            align_css = "justify-content:flex-start;" if align_str == "left" else ("justify-content:flex-end;" if align_str == "right" else "justify-content:center;")
            margin_left_css = f"margin-left:{offset_pct}%;" if offset_pct > 0 and align_str == "left" else ""
            cap_html = f'<div class="q-img-caption">{_esc_text(cap)}</div>' if cap else ""
            q_inner.append(
                f'<div class="q-img-row" style="{align_css}">'
                f'<div class="q-img-box" style="width:{width_pct}%;{margin_left_css}"><img src="{html.escape(img_uri, quote=True)}" alt="figure"/>{cap_html}</div>'
                f"</div>"
            )

        statements = q.get("statements") or []
        options = q.get("options") or []

        if q_type == "TRUE_FALSE_GROUP" and statements:
            stmt_rows: List[str] = []
            for s_idx, stmt in enumerate(statements):
                s_lbl = stmt.get("label") or chr(97 + s_idx)
                s_txt = _format_prose_html(stmt.get("text", ""))
                if q_mode == "WRITTEN":
                    chk = "[ &nbsp; ] True &nbsp; [ &nbsp; ] False" if is_en else "[ &nbsp; ] Đúng &nbsp; [ &nbsp; ] Sai"
                    stmt_rows.append(
                        f'<div class="tf-row"><div><strong>{_esc_text(s_lbl)})</strong> {s_txt}</div><div class="tf-chk">{chk}</div></div>'
                    )
                else:
                    stmt_rows.append(f'<div class="tf-row"><div><strong>{_esc_text(s_lbl)})</strong> {s_txt}</div></div>')
            q_inner.append(f'<div class="tf-list">{"".join(stmt_rows)}</div>')

        if q_type == "MATCHING" and (q.get("matchingPairs") or q.get("matching_pairs")):
            left_lines, right_lines, _ = extract_matching_display(q)
            col_a = "COLUMN A" if is_en else "CỘT A"
            col_b = "COLUMN B" if is_en else "CỘT B"
            left_cards = "".join([f'<div class="match-card">{_format_prose_html(line)}</div>' for line in left_lines])
            right_cards = "".join([f'<div class="match-card">{_format_prose_html(line)}</div>' for line in right_lines])
            q_inner.append(
                f"""
                <div class="match-grid">
                  <div class="match-col"><div class="match-hdr">{col_a}</div>{left_cards}</div>
                  <div class="match-mid"></div>
                  <div class="match-col"><div class="match-hdr">{col_b}</div>{right_cards}</div>
                </div>
                """
            )
            if q_mode == "WRITTEN" and left_lines:
                fill_str = "  ;  ".join([f"{m_i + 1} - ____" for m_i in range(len(left_lines))])
                prefix = "Pairs: " if is_en else "Ghi cặp ghép: "
                q_inner.append(f'<div class="match-fill">{_esc_text(prefix + fill_str)}</div>')

        if (q_type in ("SHORT_ANSWER", "GROUP_PASSAGE")) and q_mode != "MCQ_OMR":
            if q_mode == "OMR_2025":
                lbl = "Numeric answer (max 4 chars): [___][___][___][___]" if is_en else "Điền kết quả số (tối đa 4 ký tự): [___][___][___][___]"
                q_inner.append(f'<div class="short-ans">{_esc_text(lbl)}</div>')
            else:
                eff_q = q if (q.get("answerLines") is not None or q.get("answer_lines") is not None) else {**q, "answerLines": 1}
                line_cnt, spacing_mode, width_pct = resolve_essay_line_config(eff_q)
                lbl = "Answer:" if is_en else "Đáp án / Trả lời:"
                if line_cnt <= 1:
                    q_inner.append(
                        f'<div class="short-ans"><span>{_esc_text(lbl)}</span> '
                        f'<span class="inline-dot" style="width:{min(width_pct, 82)}%;"></span></div>'
                    )
                else:
                    q_inner.append(_render_dotted_lines_html(line_cnt, spacing_mode, width_pct, prefix_label=lbl))
        elif q_type == "MULTIPLE_RESPONSE" and q_mode == "WRITTEN":
            if statements:
                mr_rows = [f'<div class="tf-row"><div>[ &nbsp; ] <strong>{_esc_text(s.get("label") or chr(97 + i))})</strong> {_format_prose_html(s.get("text", ""))}</div></div>' for i, s in enumerate(statements)]
                q_inner.append(f'<div class="tf-list">{"".join(mr_rows)}</div>')
            elif options:
                mr_opts = [f'<div class="opt-item"><span>[ &nbsp; ]</span> <span class="opt-lbl">{_esc_text(o.get("label", "A"))}.</span> <span class="opt-txt">{_format_prose_html(o.get("text") or o.get("content") or "")}</span></div>' for o in options]
                q_inner.append(f'<div class="opt-grid">{"".join(mr_opts)}</div>')
            else:
                line_cnt, spacing_mode, width_pct = resolve_essay_line_config(q)
                q_inner.append(_render_dotted_lines_html(line_cnt, spacing_mode, width_pct))
        elif q_type == "ESSAY":
            line_cnt, spacing_mode, width_pct = resolve_essay_line_config(q)
            q_inner.append(_render_dotted_lines_html(line_cnt, spacing_mode, width_pct))
        elif q_mode == "MCQ_OMR":
            opt_cells: List[str] = []
            for opt in options:
                opt_lbl = _esc_text(opt.get("label", "A"))
                opt_raw = format_tf_option_text_for_lang(repair_latex_control_chars(str(opt.get("text") or opt.get("content") or "")), exam_lang)
                opt_cells.append(f'<div class="opt-item"><span class="opt-lbl">{opt_lbl}.</span> <span class="opt-txt">{_format_prose_html(opt_raw)}</span></div>')
            q_inner.append(f'<div class="opt-grid">{"".join(opt_cells)}</div>')

        blocks.append(f'<div class="question-item">{"".join(q_inner)}</div>')

        correct_label, full_exp = resolve_answer_key_and_explanation(q, exam_standard, exam_lang=exam_lang)
        answer_keys.append({
            "idx": display_num,
            "part_prefix": ("P2-" if is_en else "TL-") if (has_mixed_parts and is_written and part_numbering_mode == "restart") else "",
            "label": correct_label,
            "explanation": full_exp,
        })

    blocks.append(f'<div class="exam-footer">{_esc_text(end_note)}</div></div>')

    if include_answer_key and answer_keys:
        key_title = f"ANSWER KEY - TEST CODE {exam_code}" if is_en else f"BẢNG ĐÁP ÁN CHUẨN - MÃ ĐỀ {exam_code}"
        key_cells = "".join(
            [
                f'<div class="key-cell"><strong>{_esc_text(item["part_prefix"])}{"Q" if is_en else "Câu "}{item["idx"]}:</strong> {_esc_text(item["label"])}</div>'
                for item in answer_keys
            ]
        )
        exp_html = ""
        if include_explanation:
            exp_hdr = "DETAILED EXPLANATIONS & REFERENCES" if is_en else "HƯỚNG DẪN GIẢI CHI TIẾT & CĂN CỨ HỌC THUẬT"
            exp_rows = []
            for item in answer_keys:
                if item.get("explanation"):
                    q_hdr = (
                        f'{item["part_prefix"]}Question {item["idx"]} (Answer {item["label"]}):'
                        if is_en
                        else f'{item["part_prefix"]}Câu {item["idx"]} (Đáp án {item["label"]}):'
                    )
                    exp_rows.append(
                        f'<div class="exp-item"><strong>{_esc_text(q_hdr)}</strong> {_format_prose_html(item["explanation"])}</div>'
                    )
            if exp_rows:
                exp_html = f'<div class="exp-section"><div class="exp-title">{_esc_text(exp_hdr)}</div>{"".join(exp_rows)}</div>'

        blocks.append(
            f"""
            <div class="page-break"></div>
            <div class="answer-key-sheet">
              <div class="key-title">{_esc_text(key_title)}</div>
              <div class="key-grid">{key_cells}</div>
              {exp_html}
            </div>
            """
        )

    return "\n".join(blocks)


def _render_dotted_lines_html(line_cnt: int, spacing_mode: str, width_pct: int, prefix_label: str = "") -> str:
    if line_cnt <= 0:
        return ""
    height_px = 14 if spacing_mode == "compact" else (28 if spacing_mode == "wide" else 20)
    lines = "".join(
        [f'<div class="essay-line" style="height:{height_px}px;width:{width_pct}%;"></div>' for _ in range(line_cnt)]
    )
    prefix_html = f'<div class="essay-prefix">{_esc_text(prefix_label)}</div>' if prefix_label else ""
    return f'<div class="essay-lines">{prefix_html}{lines}</div>'


def render_variants_html_document(variant_bodies: List[str]) -> str:
    katex_tags = _load_katex_head_tags()
    joined_bodies = '\n<div class="page-break"></div>\n'.join(variant_bodies)
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<title>QuizGen AI Exam Print</title>
{katex_tags}
<style>
  @page {{ size: A4 portrait; margin: 14mm 15mm 15mm 15mm; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 0; font-family: "Liberation Sans", "DejaVu Sans", Arial, sans-serif; color: #0f172a; font-size: 10.5pt; line-height: 1.48; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  .page-break {{ page-break-before: always; break-before: page; }}
  .exam-sheet {{ display: flex; flex-direction: column; gap: 12px; }}
  .exam-header-box {{ border: 1.8px solid #1e293b; border-radius: 8px; padding: 12px 14px; background: #ffffff; }}
  .header-top-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; text-align: center; border-bottom: 1px solid #cbd5e1; padding-bottom: 10px; }}
  .univ {{ font-size: 9.2pt; font-weight: 700; color: #334155; text-transform: uppercase; }}
  .faculty {{ font-size: 10pt; font-weight: 800; color: #0f172a; text-transform: uppercase; margin-top: 2px; }}
  .paper-title {{ font-size: 10pt; font-weight: 800; color: #0f172a; text-transform: uppercase; }}
  .meta-line {{ font-size: 9.2pt; font-weight: 600; color: #334155; margin-top: 2px; }}
  .meta-sub {{ font-size: 8.8pt; color: #475569; margin-top: 2px; }}
  .header-bottom-row {{ padding-top: 10px; display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 9.5pt; color: #334155; }}
  .code-badge {{ padding: 4px 12px; border: 1.8px solid #0f172a; font-weight: 800; font-size: 9.8pt; color: #0f172a; text-transform: uppercase; white-space: nowrap; }}
  .part-banner {{ padding: 7px 12px; border-radius: 7px; font-weight: 800; font-size: 10pt; text-transform: uppercase; letter-spacing: 0.02em; margin-top: 6px; page-break-after: avoid; break-after: avoid; }}
  .part-i {{ background: #eff6ff; border: 1.8px solid #1e40af; color: #172554; }}
  .part-ii {{ background: #fffbeb; border: 1.8px solid #92400e; color: #451a03; margin-top: 14px; }}
  .section-header {{ padding: 6px 0 4px 0; border-bottom: 1.8px solid #1e293b; font-size: 10.2pt; font-weight: 800; color: #0f172a; text-transform: uppercase; letter-spacing: 0.02em; page-break-after: avoid; break-after: avoid; }}
  .passage-box {{ padding: 10px 12px; border-radius: 9px; background: #faf5ff; border: 1px solid #d8b4fe; font-size: 9.5pt; color: #1e293b; break-inside: avoid; }}
  .passage-title {{ font-weight: 700; color: #581c87; text-transform: uppercase; font-size: 9.2pt; margin-bottom: 5px; }}
  .passage-content {{ line-height: 1.5; }}
  .passage-img-wrap {{ text-align: center; margin-top: 8px; }}
  .passage-img-wrap img {{ max-height: 185px; max-width: 100%; border-radius: 4px; border: 1px solid #e9d5ff; }}
  .question-item {{ break-inside: avoid; page-break-inside: avoid; padding-top: 3px; }}
  .q-stem {{ font-size: 10.2pt; color: #0f172a; line-height: 1.48; }}
  .q-num {{ font-weight: 700; }}
  .q-img-row {{ display: flex; margin: 7px 0; }}
  .q-img-box {{ text-align: center; }}
  .q-img-box img {{ max-width: 100%; max-height: 240px; border-radius: 4px; border: 1px solid #e2e8f0; object-fit: contain; }}
  .q-img-caption {{ font-size: 8.5pt; color: #475569; font-style: italic; margin-top: 3px; }}
  .opt-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px 14px; padding-left: 10px; padding-top: 4px; font-size: 9.8pt; }}
  .opt-item {{ display: flex; align-items: flex-start; gap: 5px; }}
  .opt-lbl {{ font-weight: 700; flex-shrink: 0; }}
  .tf-list {{ padding-left: 10px; padding-top: 4px; display: flex; flex-direction: column; gap: 4px; font-size: 9.8pt; }}
  .tf-row {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; border-bottom: 1px solid #f1f5f9; padding-bottom: 3px; }}
  .tf-chk {{ flex-shrink: 0; font-size: 9pt; font-weight: 600; color: #334155; white-space: nowrap; }}
  .match-grid {{ display: grid; grid-template-columns: 5fr 1fr 5fr; gap: 8px; padding: 6px 0 4px 10px; font-size: 9.5pt; }}
  .match-col {{ display: flex; flex-direction: column; gap: 6px; }}
  .match-hdr {{ font-weight: 700; font-size: 8.5pt; color: #334155; text-transform: uppercase; }}
  .match-card {{ padding: 6px 8px; border-radius: 6px; background: #f8fafc; border: 1px solid #cbd5e1; min-height: 32px; display: flex; align-items: center; }}
  .match-mid {{ border-left: 1px dashed #cbd5e1; border-right: 1px dashed #cbd5e1; }}
  .match-fill {{ padding-left: 10px; font-size: 9.5pt; color: #334155; padding-top: 3px; }}
  .short-ans {{ padding: 5px 0 2px 10px; font-size: 9.8pt; color: #334155; display: flex; align-items: flex-end; gap: 6px; }}
  .inline-dot {{ display: inline-block; border-bottom: 1.2px dotted #64748b; height: 14px; }}
  .essay-lines {{ padding: 4px 0 2px 10px; }}
  .essay-prefix {{ font-size: 9.2pt; font-weight: 600; color: #475569; margin-bottom: 2px; }}
  .essay-line {{ border-bottom: 1.1px dotted #64748b; }}
  .exam-footer {{ margin-top: 10px; padding-top: 10px; border-top: 1px solid #cbd5e1; text-align: center; font-size: 9.2pt; font-weight: 700; color: #475569; text-transform: uppercase; }}
  .answer-key-sheet {{ display: flex; flex-direction: column; gap: 12px; }}
  .key-title {{ text-align: center; font-size: 12pt; font-weight: 800; color: #0f172a; text-transform: uppercase; border-bottom: 2px solid #0f172a; padding-bottom: 6px; }}
  .key-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; font-size: 9.5pt; }}
  .key-cell {{ padding: 5px 8px; border: 1px solid #cbd5e1; border-radius: 4px; background: #f8fafc; }}
  .exp-section {{ margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }}
  .exp-title {{ font-size: 10.5pt; font-weight: 800; color: #0f172a; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }}
  .exp-item {{ font-size: 9.5pt; line-height: 1.45; color: #1e293b; }}
</style>
</head>
<body>
{joined_bodies}
<script>
  document.addEventListener("DOMContentLoaded", function() {{
    if (typeof renderMathInElement === "function") {{
      renderMathInElement(document.body, {{
        delimiters: [
          {{ left: "$$", right: "$$", display: true }},
          {{ left: "$", right: "$", display: false }},
          {{ left: "\\\\(", right: "\\\\)", display: false }},
          {{ left: "\\\\[", right: "\\\\]", display: true }}
        ],
        throwOnError: false,
        strict: false
      }});
    }}
  }});
</script>
</body>
</html>"""


def render_html_to_pdf_bytes_chromium(html_doc: str, timeout_sec: int = 45) -> Optional[bytes]:
    chrome_bin = find_chromium_binary()
    if not chrome_bin:
        return None
    with _CHROMIUM_RENDER_SEM:
        tmpdir = tempfile.mkdtemp(prefix="qg_pdf_")
        try:
            html_path = Path(tmpdir) / "exam.html"
            pdf_path = Path(tmpdir) / "exam.pdf"
            user_data_dir = Path(tmpdir) / "profile"
            if (_STATIC_KATEX_DIR / "fonts").exists():
                shutil.copytree(_STATIC_KATEX_DIR / "fonts", Path(tmpdir) / "fonts", dirs_exist_ok=True)
            html_path.write_text(html_doc, encoding="utf-8")
            cmd = [
                chrome_bin,
                "--headless=new",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--disable-extensions",
                "--no-first-run",
                "--disable-background-networking",
                "--host-resolver-rules=MAP * ~NOTFOUND",
                f"--user-data-dir={user_data_dir}",
                "--no-pdf-header-footer",
                f"--print-to-pdf={pdf_path}",
                html_path.as_uri(),
            ]
            try:
                res = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=timeout_sec,
                    check=False,
                )
                if res.returncode == 0 and pdf_path.exists():
                    out_bytes = pdf_path.read_bytes()
                    if len(out_bytes) > 500 and out_bytes[:4] == b"%PDF":
                        return out_bytes
            except Exception:
                return None
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
    return None
