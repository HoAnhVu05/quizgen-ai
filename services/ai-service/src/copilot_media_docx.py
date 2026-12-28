# -*- coding: utf-8 -*-
"""DOCX exam builder & chat question extractor for Quanta Copilot."""

from __future__ import annotations

import io
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

try:
    from .copilot_media_text import (
        _clean_latex_for_word,
        _set_element_fonts,
        _vn_now,
        clean_latex_to_text,
        clean_stray_u,
        enforce_document_fonts,
        resolve_option_label,
        set_run_font,
        slugify_vietnamese_filename,
    )
except (ImportError, ValueError):
    from copilot_media_text import (
        _clean_latex_for_word,
        _set_element_fonts,
        _vn_now,
        clean_latex_to_text,
        clean_stray_u,
        enforce_document_fonts,
        resolve_option_label,
        set_run_font,
        slugify_vietnamese_filename,
    )

def _exports_dir() -> str:
    mod_name = f"{__package__}.copilot_media" if __package__ else "copilot_media"
    mod = sys.modules.get(mod_name)
    return getattr(mod, "CHAT_EXPORTS_DIR", "") if mod else ""


def build_questions_docx_bytes(
    title: str,
    questions: List[Dict[str, Any]],
    subtitle: str = "Biên soạn bởi Quanta Copilot — QuizGen AI",
    subject: str = "Khoa học Tự nhiên & Kỹ thuật",
    exam_code: str = "QZ-01",
    duration_minutes: int = 60,
) -> Tuple[bytes, str]:
    """Tạo file Microsoft Word (.docx) chuẩn A4 khảo thí từ danh sách câu hỏi và trả về (bytes, safe_filename)."""
    doc = Document()

    # Căn lề khổ giấy A4 chuẩn khảo thí 2.0 cm (0.75 in)
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    # Thiết lập font Normal chuẩn OpenXML
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)
    _set_element_fonts(style.element.get_or_add_rPr())

    # 1. Header bảng 2 cột đối xứng chuẩn hành chính khảo thí
    header_table = doc.add_table(rows=1, cols=2)
    header_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell_left, cell_right = header_table.rows[0].cells
    cell_left.width = Inches(3.4)
    cell_right.width = Inches(3.6)

    p_left = cell_left.paragraphs[0]
    p_left.paragraph_format.space_after = Pt(2)
    p_left.paragraph_format.line_spacing = 1.15
    r_hdr_l1 = p_left.add_run("BỘ GIÁO DỤC VÀ ĐÀO TẠO\n")
    r_hdr_l1.bold = True
    r_hdr_l1.font.size = Pt(10)
    r_hdr_l2 = p_left.add_run("TRƯỜNG ĐẠI HỌC QUIZGEN AI\n-------------------")
    r_hdr_l2.font.size = Pt(9.5)

    p_right = cell_right.paragraphs[0]
    p_right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_right.paragraph_format.space_after = Pt(2)
    p_right.paragraph_format.line_spacing = 1.15
    r_hdr_r1 = p_right.add_run("ĐỀ THI TRẮC NGHIỆM HỌC KỲ\n")
    r_hdr_r1.bold = True
    r_hdr_r1.font.size = Pt(10)
    clean_subject = clean_latex_to_text(subject or "Khoa học Tự nhiên & Kỹ thuật")
    r_hdr_r2 = p_right.add_run(f"Học phần: {clean_subject}\nThời gian: {duration_minutes} phút | Mã đề: {exam_code}\n")
    r_hdr_r2.font.size = Pt(9.5)
    r_hdr_r3 = p_right.add_run("(Thí sinh không được sử dụng tài liệu)")
    r_hdr_r3.italic = True
    r_hdr_r3.font.size = Pt(8.5)

    doc.add_paragraph("")

    # 2. Tiêu đề đề thi chính giữa
    clean_title = clean_latex_to_text(title or "ĐỀ THI TRẮC NGHIỆM QUIZGEN AI")
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(2)
    r_title = p_title.add_run(clean_title.upper())
    r_title.bold = True
    r_title.font.size = Pt(13.5)
    r_title.font.color.rgb = RGBColor(0x00, 0x5B, 0x5E)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(8)
    r_sub = p_sub.add_run(
        f"{subtitle} · Ngày xuất: {_vn_now().strftime('%d/%m/%Y %H:%M')} · Số lượng: {len(questions)} câu"
    )
    r_sub.italic = True
    r_sub.font.size = Pt(9.5)
    r_sub.font.color.rgb = RGBColor(0x55, 0x66, 0x77)

    # 3. Danh sách câu hỏi
    answer_keys: List[Dict[str, Any]] = []
    last_passage_id = None
    for idx, q in enumerate(questions, 1):
        # Hỗ trợ câu hỏi chùm (Reading Passage / Case Study): Render khối bài đọc 1 lần
        passage_data = q.get("passageData") or q.get("passage_data")
        if passage_data:
            p_id = passage_data.get("id") or passage_data.get("title")
            if p_id != last_passage_id:
                last_passage_id = p_id
                p_pas = doc.add_paragraph()
                p_pas.paragraph_format.space_before = Pt(10)
                p_pas.paragraph_format.space_after = Pt(4)
                p_pas.paragraph_format.left_indent = Inches(0.2)
                r_pas_h = p_pas.add_run(f"BÀI ĐỌC / TÌNH HUỐNG DÙNG CHUNG: {passage_data.get('title', '')}\n")
                r_pas_h.bold = True
                r_pas_h.font.size = Pt(10.5)
                r_pas_c = p_pas.add_run(clean_latex_to_text(passage_data.get("content", "")))
                r_pas_c.italic = True
                r_pas_c.font.size = Pt(10)

        q_text = clean_latex_to_text(q.get("question") or q.get("question_text") or "")
        bloom = q.get("bloomLevel") or q.get("bloom_level") or ""
        options = q.get("options") or []

        p_q = doc.add_paragraph()
        p_q.paragraph_format.space_before = Pt(6)
        p_q.paragraph_format.space_after = Pt(2)
        r_num = p_q.add_run(f"Câu {idx}")
        r_num.bold = True
        if bloom:
            r_bloom = p_q.add_run(f" [{bloom}]")
            r_bloom.italic = True
            r_bloom.font.size = Pt(9.5)
            r_bloom.font.color.rgb = RGBColor(0x00, 0x86, 0x89)
        p_q.add_run(f": {q_text}")

        # In danh sách phương án A, B, C, D
        if isinstance(options, list):
            for o_idx, opt in enumerate(options):
                if isinstance(opt, dict):
                    opt_label = opt.get("label") or opt.get("id") or chr(65 + o_idx)
                    if len(str(opt_label)) > 1 or str(opt_label).upper() not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                        opt_label = chr(65 + o_idx)
                    otext = clean_latex_to_text(opt.get("text") or "")
                else:
                    opt_label = chr(65 + o_idx)
                    otext = clean_latex_to_text(str(opt))

                # Tránh trùng lặp ký hiệu phương án (ví dụ A. A. Nội dung)
                otext = re.sub(r'^[A-Za-z0-9][\.:\)]\s*', '', otext).strip()

                p_opt = doc.add_paragraph()
                p_opt.paragraph_format.left_indent = Inches(0.3)
                p_opt.paragraph_format.space_after = Pt(1.5)
                r_lbl = p_opt.add_run(f"{str(opt_label).upper()}. ")
                r_lbl.bold = True
                p_opt.add_run(otext)

        # Chuẩn hóa đáp án và lời giải
        raw_ans = q.get("correctAnswerId") or q.get("correct_answer_id") or ""
        clean_ans_label = resolve_option_label(raw_ans, options)
        explanation = clean_latex_to_text(q.get("explanation") or "")
        answer_keys.append({
            "idx": idx,
            "label": clean_ans_label,
            "explanation": explanation,
        })

    # 4. Trang Bảng đáp án & Lời giải chi tiết
    doc.add_page_break()
    ans_h = doc.add_paragraph()
    ans_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ans_h.paragraph_format.space_after = Pt(6)
    r_ah = ans_h.add_run("BẢNG ĐÁP ÁN & HƯỚNG DẪN GIẢI CHI TIẾT")
    r_ah.bold = True
    r_ah.font.size = Pt(13)
    r_ah.font.color.rgb = RGBColor(0x00, 0x5B, 0x5E)

    # 5. Bảng ma trận đáp án 5 cột chuẩn exam-service
    if answer_keys:
        col_count = 5
        ans_table = doc.add_table(rows=1, cols=col_count)
        ans_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        ans_table.style = 'Table Grid'

        hdr_cells = ans_table.rows[0].cells
        for c_i in range(col_count):
            p_hdr = hdr_cells[c_i].paragraphs[0]
            p_hdr.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_hdr = p_hdr.add_run("Câu - ĐA")
            r_hdr.bold = True
            r_hdr.font.size = Pt(10)

        row_cells = None
        for i, item in enumerate(answer_keys):
            col_idx = i % col_count
            if col_idx == 0:
                row_cells = ans_table.add_row().cells
            p_c = row_cells[col_idx].paragraphs[0]
            p_c.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_c = p_c.add_run(f"Câu {item['idx']}: {item['label']}")
            r_c.font.size = Pt(10)

    # 6. Phần Hướng dẫn giải chi tiết (nếu có giải thích)
    has_explanations = any(item.get("explanation") for item in answer_keys)
    if has_explanations:
        doc.add_paragraph("")
        p_exp_h = doc.add_paragraph()
        p_exp_h.paragraph_format.space_before = Pt(8)
        p_exp_h.paragraph_format.space_after = Pt(4)
        r_eh = p_exp_h.add_run("HƯỚNG DẪN GIẢI CHI TIẾT & CĂN CỨ HỌC THUẬT")
        r_eh.bold = True
        r_eh.font.size = Pt(11.5)
        r_eh.font.color.rgb = RGBColor(0x00, 0x5B, 0x5E)

        for item in answer_keys:
            if item.get("explanation"):
                p_item = doc.add_paragraph()
                p_item.paragraph_format.space_before = Pt(3)
                p_item.paragraph_format.space_after = Pt(2)
                r_num = p_item.add_run(f"Câu {item['idx']} (Đáp án {item['label']}): ")
                r_num.bold = True
                p_item.add_run(item["explanation"])

    # 7. Đính kèm Phiếu trả lời trắc nghiệm OMR ở trang cuối nếu đề có câu hỏi chọn phương án A-D
    has_mcq_options = any(isinstance(q.get("options"), list) and len(q.get("options") or []) >= 2 for q in questions)
    if has_mcq_options:
        doc.add_page_break()
        p_omr_h = doc.add_paragraph()
        p_omr_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_omr_h.paragraph_format.space_after = Pt(4)
        r_omr_h = p_omr_h.add_run(f"PHIẾU TRẢ LỜI TRẮC NGHIỆM (OMR) — MÃ ĐỀ {exam_code}")
        r_omr_h.bold = True
        r_omr_h.font.size = Pt(12.5)
        r_omr_h.font.color.rgb = RGBColor(0x00, 0x5B, 0x5E)

        p_omr_info = doc.add_paragraph()
        p_omr_info.paragraph_format.space_after = Pt(6)
        p_omr_info.add_run(
            f"Học phần: {clean_subject}   |   Thời gian: {duration_minutes} phút\n"
            "Họ và tên thí sinh: .......................................................   Số báo danh: [  ][  ][  ][  ][  ][  ]"
        ).font.size = Pt(10)

        omr_rows = max(len(questions), 20)
        omr_cols = 2
        per_col = (omr_rows + 1) // 2
        omr_tbl = doc.add_table(rows=per_col + 1, cols=omr_cols)
        omr_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        omr_tbl.style = "Table Grid"
        for c_i in range(omr_cols):
            p_ch = omr_tbl.rows[0].cells[c_i].paragraphs[0]
            p_ch.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_ch = p_ch.add_run("Câu   |   Phương án tô (A - B - C - D)")
            r_ch.bold = True
            r_ch.font.size = Pt(9.5)
        for r_i in range(per_col):
            for c_i in range(omr_cols):
                q_no = c_i * per_col + r_i + 1
                cell = omr_tbl.rows[r_i + 1].cells[c_i]
                p_cell = cell.paragraphs[0]
                p_cell.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if q_no <= omr_rows:
                    r_q = p_cell.add_run(f"Câu {q_no:02d}:    ( A )    ( B )    ( C )    ( D )")
                    r_q.font.size = Pt(9.5)

    # Đảm bảo 100% runs mang đúng font OpenXML (Times New Roman cho mọi bảng mã)
    enforce_document_fonts(doc, "Times New Roman")

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    slug = slugify_vietnamese_filename(title or "de_thi_quanta")
    filename = f"{slug}_{_vn_now().strftime('%Y%m%d_%H%M%S')}.docx"
    return buf.getvalue(), filename


def extract_questions_from_chat_text(raw_text: str) -> List[Dict[str, Any]]:
    """Bóc tách tự động danh sách câu hỏi trắc nghiệm từ văn bản tin nhắn chat của Quanta."""
    if not raw_text or len(raw_text) < 40:
        return []
    questions: List[Dict[str, Any]] = []

    # Xác định tài liệu có dùng tiền tố "Câu/Question/Bài" để tránh bóc tách nhầm danh sách đánh số trong nội dung câu hỏi
    has_explicit_prefix = bool(re.search(r'(?:^|\n)(?:\#{1,4}\s*)?(?:\*\*)?(?:Câu|Question|Bài)\s*\d+', raw_text, re.IGNORECASE))
    prefix_pat = r'(?:Câu|Question|Bài)\s*' if has_explicit_prefix else r'(?:(?:Câu|Question|Bài)\s*)?'

    # Header regex: hỗ trợ tiêu đề Markdown (###, **), số thứ tự, nhãn Bloom trong ngoặc đơn/ngoặc vuông/sau gạch nối
    # Hỗ trợ: **Câu 1 (Nhận biết):**, **Câu 1: (Nhận biết)**, **Câu 1. [Nhận biết]**, Câu 1 - Thông hiểu:, **1. (Nhận biết)**
    q_start_pat = (
        r'(?:^|\n)(?:\#{1,4}\s*)?(?:\*\*)?' + prefix_pat + r'(\d+)'
        r'(?:[\.:\)]|\s)*'
        r'(?:[\(\[]\s*([^\)\]]+)\s*[\)\]]|\-\s*([A-Za-zÀ-ỹ\s]+))?'
        r'[\.:\-\)]*\s*(?:\*\*)?[:\.\-]?\s*'
    )
    q_next_pat = r'(?=\n(?:\#{1,4}\s*)?(?:\*\*)?' + prefix_pat + r'\d+(?:[\.:\)]|\s*(?:[\(\[]|[A-Za-zÀ-ỹ]))|\Z)'
    pattern = re.compile(q_start_pat + r'(.*?)' + q_next_pat, re.DOTALL | re.IGNORECASE)
    matches = pattern.findall(raw_text)

    for q_idx, (num_str, bloom_paren, bloom_dash, block) in enumerate(matches, 1):
        # Trích xuất phương án A, B, C, D (hỗ trợ bullet *, -, bold **A.**, (A), [A], A.)
        opt_pattern = re.compile(
            r'(?:^|\n)\s*(?:\*|\-)?\s*(?:\*\*)?(?:(?:\(([A-D])\)|\[([A-D])\]|([A-D])[\.:\)]))(?:\*\*)?\s*(.*?)(?=(?:\n\s*(?:\*|\-)?\s*(?:\*\*)?(?:(?:\([A-D]\)|\[[A-D]\]|[A-D][\.:\)]))(?:\*\*)?|\n\s*(?:\*|\-)?\s*(?:\*\*)?(?:Đáp\s*án|Đ/a|Correct|Key|Giải\s*thích|Lời\s*giải)|\Z))',
            re.DOTALL | re.IGNORECASE,
        )
        opt_matches = opt_pattern.findall(block)
        ans_match = re.search(r'(?:Đáp\s*án(?:\s*đúng)?(?:\s*là)?|Đ/a|Correct(?:\s*answer)?|Key)[\s*:]+[\(\[]?([A-D])[\)\]]?', block, re.IGNORECASE)
        expl_match = re.search(
            r'(?:Giải\s*thích|Lời\s*giải|Explanation)[\s*:]+(.*?)(?=\n\s*(?:\*|\-)?\s*(?:\*\*)?(?:(?:\([A-D]\)|\[[A-D]\]|[A-D][\.:\)])|' + prefix_pat + r'\d+)|\Z)',
            block,
            re.IGNORECASE | re.DOTALL,
        )
        q_text_match = re.split(r'\n\s*(?:\*|\-)?\s*(?:\*\*)?(?:(?:\([A-D]\)|\[[A-D]\]|[A-D][\.:\)]))', block)[0].strip()
        q_text = clean_stray_u(re.sub(r'(?:^[\*#\s]+)|(?:[\*#\s]+$)', '', q_text_match).strip())

        bloom_lvl = (bloom_paren or bloom_dash or '').strip()
        # Loại bỏ nhãn bloom nếu vẫn còn bám ở đầu thân câu hỏi
        if not bloom_lvl:
            b_head = re.match(r'^(?:[\(\[]\s*([^\)\]]+)\s*[\)\]]|\-\s*([A-Za-zÀ-ỹ\s]+))\s*[:\.]?\s*', q_text)
            if b_head:
                bloom_lvl = (b_head.group(1) or b_head.group(2) or '').strip()
                q_text = re.sub(r'(?:^[\*#\s]+)|(?:[\*#\s]+$)', '', q_text[b_head.end():]).strip()
        else:
            q_text = re.sub(r'^(?:[\(\[]\s*[^\)\]]+\s*[\)\]]|\-\s*[A-Za-zÀ-ỹ\s]+)\s*[:\.]?\s*', '', q_text).strip()
            q_text = re.sub(r'(?:^[\*#\s]+)|(?:[\*#\s]+$)', '', q_text).strip()

        options = []
        for o_tuple in opt_matches:
            lbl = (o_tuple[0] or o_tuple[1] or o_tuple[2]).upper()
            txt = clean_stray_u(re.sub(r'(?:^[\*_\s]+)|(?:[\*_\s]+$)', '', o_tuple[3]).strip())
            # Tránh lặp nhãn A. A. Nội dung
            txt = re.sub(r'^[A-D][\.:\)]\s*', '', txt).strip()
            options.append({"id": lbl, "label": lbl, "text": txt})

        if len(options) >= 2:
            raw_expl = expl_match.group(1).strip() if expl_match else "Theo kiến thức chuyên môn."
            expl_text = clean_stray_u(re.sub(r'(?:^[\*_\s]+)|(?:[\*_\s]+$)', '', raw_expl).strip())
            bloom_clean = bloom_lvl if bloom_lvl else "Thông hiểu"
            questions.append({
                "id": f"q-{q_idx}",
                "question": q_text,
                "options": options,
                "correctAnswerId": ans_match.group(1).upper() if ans_match else "A",
                "correct_answer_id": ans_match.group(1).upper() if ans_match else "A",
                "explanation": expl_text,
                "bloomLevel": bloom_clean,
            })
    return questions


def save_questions_docx_file(
    title: str,
    questions: List[Dict[str, Any]],
    exports_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Lưu file .docx vào CHAT_EXPORTS_DIR và trả về metadata + downloadUrl."""
    exports_dir = exports_dir or _exports_dir()
    os.makedirs(exports_dir, exist_ok=True)
    raw_bytes, display_name = build_questions_docx_bytes(title, questions)
    disk_name = f"{uuid4().hex[:12]}_{display_name}"
    file_path = os.path.join(exports_dir, disk_name)
    with open(file_path, "wb") as f:
        f.write(raw_bytes)
    return {
        "fileName": display_name,
        "diskName": disk_name,
        "sizeBytes": len(raw_bytes),
        "downloadUrl": f"/api/v1/ai/chat/exports/{disk_name}",
        "questionCount": len(questions),
    }
