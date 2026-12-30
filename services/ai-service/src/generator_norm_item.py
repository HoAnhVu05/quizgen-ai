# -*- coding: utf-8 -*-
"""Per-question option clamping, OMR distractor synthesis, and item builder."""
from __future__ import annotations
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
try:
    from .quality_guard import repair_latex_control_chars, repair_question_strings
except ImportError:
    from src.quality_guard import repair_latex_control_chars, repair_question_strings


def _build_normalized_question_item(bloom, chunk_id, clean_evidence, conf, correct_id, has_img, idx, img_caption, img_url, normalized, normalized_options, opt_labels, page_num, q, q_chapter, q_doc_id, q_id, q_text, q_textbook_name, raw_options, self, target_lang):
    q_type = q.get("questionType") or q.get("question_type") or "SINGLE_CHOICE"
    q_exam_std = q.get("examStandard") or q.get("exam_standard") or "UNIVERSITY_ABCD"
    q_answer_mode = self._resolve_section_answer_mode(
        q_type,
        q.get("answerMode") or q.get("answer_mode") or ("MCQ_OMR" if normalized_options else None),
        q_exam_std,
    )

    if q_answer_mode == "MCQ_OMR" and len(normalized_options) > 4:
        # Khóa chuẩn 4 lựa chọn A-D cho phiếu tô OMR (loại bỏ E/F dư hoặc stub "Phương án E")
        kept_4 = [o for o in normalized_options if str(o.get("text") or "").strip().lower() not in ("phương án e", "phương án f", "option e", "option f")]
        if len(kept_4) > 4:
            corr_idx = next((i for i, o in enumerate(kept_4) if o.get("id") == correct_id), -1)
            if corr_idx >= 4:
                kept_4[3] = {**kept_4[corr_idx], "id": "opt-d", "label": "D"}
                correct_id = "opt-d"
            kept_4 = kept_4[:4]
        for slot_i, slot_opt in enumerate(kept_4[:4]):
            std_lbl = ["A", "B", "C", "D"][slot_i]
            old_id = slot_opt.get("id") or f"opt-{std_lbl.lower()}"
            new_id = f"opt-{std_lbl.lower()}"
            if correct_id == old_id:
                correct_id = new_id
            slot_opt["id"] = new_id
            slot_opt["label"] = std_lbl
        normalized_options = kept_4

    # Nếu tài liệu/câu hỏi không dùng Tiếng Việt -> chuẩn hóa nhãn Đúng/Sai sang T/F thay vì Đ/S
    q_has_vi_diacritics = any(ch in "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ" for ch in str(q_text or ""))
    eff_is_vi = (target_lang == "vi") or q_has_vi_diacritics
    t_tok = "Đ" if eff_is_vi else "T"
    f_tok = "S" if eff_is_vi else "F"

    if q_answer_mode == "MCQ_OMR":
        if q_type == "TRUE_FALSE_GROUP" and not eff_is_vi and normalized_options:
            for opt in normalized_options:
                opt_t = str(opt.get("text") or "")
                opt_t = re.sub(r"([a-dA-D])\s*-\s*Đ\b", r"\1-T", opt_t)
                opt_t = re.sub(r"([a-dA-D])\s*-\s*S\b", r"\1-F", opt_t)
                opt["text"] = opt_t

        if q_type == "TRUE_FALSE_GROUP" and (not normalized_options or len(normalized_options) < 4):
            stmts = q.get("statements") or []
            true_seq = ", ".join(
                f"{(s.get('label') or chr(97 + s_i))}-{t_tok if s.get('isCorrect') else f_tok}"
                for s_i, s in enumerate(stmts[:4])
            ) or f"a-{t_tok}, b-{f_tok}, c-{t_tok}, d-{f_tok}"
            inv_seq = ", ".join(
                f"{(s.get('label') or chr(97 + s_i))}-{f_tok if s.get('isCorrect') else t_tok}"
                for s_i, s in enumerate(stmts[:4])
            ) or f"a-{f_tok}, b-{t_tok}, c-{f_tok}, d-{t_tok}"
            cand_pool = [
                f"a-{t_tok}, b-{t_tok}, c-{f_tok}, d-{f_tok}",
                inv_seq,
                f"a-{f_tok}, b-{t_tok}, c-{f_tok}, d-{t_tok}",
                f"a-{t_tok}, b-{f_tok}, c-{f_tok}, d-{t_tok}",
                f"a-{f_tok}, b-{f_tok}, c-{t_tok}, d-{t_tok}",
            ]
            distractors = []
            for c_seq in cand_pool:
                if c_seq != true_seq and c_seq not in distractors:
                    distractors.append(c_seq)
                if len(distractors) == 3:
                    break
            corr_slot = idx % 4
            slot_texts = [distractors[0], distractors[1], distractors[2]]
            slot_texts.insert(corr_slot, true_seq)
            normalized_options = [
                {"id": f"opt-{opt_labels[s_i].lower()}", "label": opt_labels[s_i], "text": slot_texts[s_i]}
                for s_i in range(4)
            ]
            correct_id = f"opt-{opt_labels[corr_slot].lower()}"
        elif q_type == "MATCHING" and (not normalized_options or len(normalized_options) < 4):
            m_pairs = q.get("matchingPairs") or q.get("matching_pairs") or []
            n_p = max(1, len(m_pairs))
            right_letters = [chr(97 + m_i) for m_i in range(n_p)]
            correct_seq = ", ".join(f"{m_i + 1}-{right_letters[m_i]}" for m_i in range(n_p))
            perm1 = ", ".join(f"{m_i + 1}-{right_letters[(m_i + 1) % n_p]}" for m_i in range(n_p))
            perm2 = ", ".join(f"{m_i + 1}-{right_letters[(m_i + 2) % n_p]}" for m_i in range(n_p))
            perm3 = ", ".join(f"{m_i + 1}-{right_letters[(n_p - 1 - m_i) % n_p]}" for m_i in range(n_p))
            corr_slot = idx % 4
            m_dists = [perm1, perm2, perm3 if perm3 != correct_seq else perm1 + (" (alt)" if not eff_is_vi else " (đảo)")]
            m_dists.insert(corr_slot, correct_seq)
            normalized_options = [
                {"id": f"opt-{opt_labels[s_i].lower()}", "label": opt_labels[s_i], "text": m_dists[s_i]}
                for s_i in range(4)
            ]
            correct_id = f"opt-{opt_labels[corr_slot].lower()}"
        elif not normalized_options:
            ph_prefix = "Phương án" if eff_is_vi else "Option"
            normalized_options = [
                {"id": "opt-a", "label": "A", "text": f"{ph_prefix} A"},
                {"id": "opt-b", "label": "B", "text": f"{ph_prefix} B"},
                {"id": "opt-c", "label": "C", "text": f"{ph_prefix} C"},
                {"id": "opt-d", "label": "D", "text": f"{ph_prefix} D"},
            ]
        elif len(normalized_options) < 4:
            ph_prefix = "Phương án" if eff_is_vi else "Option"
            while len(normalized_options) < 4:
                curr_idx = len(normalized_options)
                lbl = opt_labels[curr_idx]
                normalized_options.append({
                    "id": f"opt-{lbl.lower()}",
                    "label": lbl,
                    "text": f"{ph_prefix} {lbl}"
                })
    else:
        normalized_options = []
        correct_id = ""

    corr_fallback_flagged = False
    if normalized_options and correct_id not in [o["id"] for o in normalized_options]:
        match_by_label = [o["id"] for o in normalized_options if o["label"].lower() == str(correct_id).lower() or o["label"].lower() == str(correct_id).replace("opt-", "").lower()]
        if match_by_label:
            correct_id = match_by_label[0]
        else:
            correct_id = normalized_options[0]["id"]
            corr_fallback_flagged = True

    # Chuẩn hóa danh sách correctAnswerIds (chống lỗi AI trả label "B", "C", "D" hoặc thiếu khớp opt.id)
    raw_c_ids = q.get("correctAnswerIds") or q.get("correct_answer_ids")
    normalized_c_ids = None
    if normalized_options:
        opt_id_set = {o["id"] for o in normalized_options}
        label_to_opt_id = {o["label"].upper(): o["id"] for o in normalized_options}
        tokens = []
        if isinstance(raw_c_ids, list):
            tokens = [str(x).strip() for x in raw_c_ids if str(x).strip()]
        elif isinstance(raw_c_ids, str) and raw_c_ids.strip():
            tokens = [t.strip() for t in re.split(r"[,;\s]+", raw_c_ids.strip()) if t.strip()]

        mapped_ids = []
        for tok in tokens:
            if tok in opt_id_set:
                mapped_ids.append(tok)
            else:
                up_tok = re.sub(r"^opt[-_]", "", tok, flags=re.IGNORECASE).strip().upper()
                if up_tok in label_to_opt_id:
                    mapped_ids.append(label_to_opt_id[up_tok])
        # Nếu option có gắn sẵn isCorrect: True mà mảng tokens rỗng thì thu thập tự động
        if not mapped_ids:
            flagged_ids = [o["id"] for o in (raw_options if isinstance(raw_options, list) else []) if isinstance(o, dict) and o.get("isCorrect") and (o.get("id") or f"opt-{str(o.get('label', '')).lower()}") in opt_id_set]
            mapped_ids = flagged_ids
        # Loại trùng giữ nguyên thứ tự
        seen_cid = set()
        dedup_cids = [x for x in mapped_ids if not (x in seen_cid or seen_cid.add(x))]
        if dedup_cids:
            normalized_c_ids = dedup_cids
            if correct_id not in normalized_c_ids:
                correct_id = normalized_c_ids[0]
        elif q_type == "MULTIPLE_RESPONSE":
            normalized_c_ids = [correct_id]

    # Tự động nhận diện công thức LaTeX nếu chứa ký hiệu $
    has_formula = bool(
        q.get("has_formula") or 
        q.get("hasFormula") or 
        ("$" in q_text) or 
        any("$" in opt.get("text", "") for opt in normalized_options)
    )

    raw_short = q.get("shortAnswer")
    if raw_short is None:
        raw_short = q.get("short_answer")
    if raw_short is None and q_type == "SHORT_ANSWER" and q_answer_mode != "MCQ_OMR":
        raw_short = q.get("answer") or q.get("correctAnswer") or q.get("correct_answer")
    clean_short = None
    if q_type == "SHORT_ANSWER" or (q_type == "GROUP_PASSAGE" and q_answer_mode == "WRITTEN"):
        s_val = str(raw_short).strip() if raw_short is not None else ""
        if q_answer_mode == "OMR_2025":
            # Ép chuẩn Bộ GD&ĐT 2025: chỉ nhận số (-, ,, 0-9 tối đa 4 ký tự)
            m_num = re.search(r"[-+]?\d+(?:[.,]\d+)?", s_val.replace(" ", ""))
            if not m_num:
                exp_text = str(q.get("explanation") or "")
                m_num = re.search(r"(?:đáp\s*án|kết\s*quả|bằng|=|là)\s*[:=]?\s*([\-+]?\d+(?:[.,]\d+)?)", exp_text, re.IGNORECASE)
            num_str = m_num.group(1) if m_num and m_num.lastindex else (m_num.group(0) if m_num else "0")
            num_str = num_str.replace("+", "").replace(".", ",")
            if len(num_str) > 4:
                corr_fallback_flagged = True
                num_str = num_str[:4].rstrip(",")
            clean_short = num_str
        elif q_answer_mode == "WRITTEN":
            if not s_val or s_val.lower() in ("null", "none"):
                exp_text = str(q.get("explanation") or "")
                m_ans = re.search(r"(?:đáp\s*án|kết\s*quả|bằng|=|là)\s*[:=]?\s*([\-+]?\d+(?:[.,]\d+)?)", exp_text, re.IGNORECASE)
                s_val = m_ans.group(1) if m_ans else (str(q.get("sampleAnswer") or "").strip() or "Xem hướng dẫn giải")
            clean_short = s_val
        else:
            clean_short = s_val if s_val and s_val.lower() not in ("null", "none") else None

    norm_sample_ans = q.get("sampleAnswer") or q.get("sample_answer")
    norm_rubric = q.get("essayRubric") or q.get("essay_rubric") or q.get("rubric")
    if q_type == "ESSAY":
        if not str(norm_sample_ans or "").strip():
            norm_sample_ans = str(q.get("explanation") or q.get("answer") or q.get("shortAnswer") or "").strip() or None
        if isinstance(norm_rubric, list):
            norm_rubric = [
                {
                    "id": str(rb.get("id") or f"rb-{ri + 1}"),
                    "step": str(rb.get("step") or rb.get("criterion") or rb.get("description") or "").strip(),
                    "score": float(rb.get("score") or rb.get("points") or 0.5),
                }
                for ri, rb in enumerate(norm_rubric)
                if isinstance(rb, dict) and str(rb.get("step") or rb.get("criterion") or rb.get("description") or "").strip()
            ] or None
        if not norm_rubric and norm_sample_ans:
            norm_rubric = [
                {"id": "rb-1", "step": "Xác định đúng giả thiết & cơ sở lý thuyết liên quan", "score": 0.4},
                {"id": "rb-2", "step": "Trình bày các bước lập luận/biến đổi chính xác", "score": 0.4},
                {"id": "rb-3", "step": "Kết luận chuẩn xác & đầy đủ đơn vị/điều kiện", "score": 0.2},
            ]

    def _safe_bool(val: Any) -> bool:
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            return val.strip().lower() in ("1", "true", "yes", "on")
        return bool(val)

    is_fb_flag = _safe_bool(q.get("isFallback") if "isFallback" in q else q.get("is_fallback"))
    raw_nr = _safe_bool(q.get("needsReview") if "needsReview" in q else q.get("needs_review"))
    eff_nr = raw_nr or is_fb_flag or corr_fallback_flagged
    eff_critic_note = q.get("criticNote") or q.get("critic_note")
    if corr_fallback_flagged and not eff_critic_note:
        eff_critic_note = "Cần kiểm tra lại đáp án đúng/giá trị OMR 2025 do AI trả lệch chuẩn."
    item = {
        "id": q_id,
        "documentId": q_doc_id,
        "document_id": q_doc_id,
        "sourceChunkId": chunk_id,
        "source_chunk_id": chunk_id,
        "sourceEvidence": clean_evidence,
        "source_evidence": clean_evidence,
        "pageNumber": page_num,
        "page_number": page_num,
        "textbookName": q_textbook_name,
        "textbook_name": q_textbook_name,
        "chapter": q_chapter,
        "bloomLevel": bloom,
        "bloom_level": bloom,
        "question": q_text,
        "hasImage": has_img,
        "has_image": has_img,
        "imageUrl": img_url,
        "image_url": img_url,
        "imageCaption": img_caption,
        "image_caption": img_caption,
        "hasFormula": has_formula,
        "has_formula": has_formula,
        "questionType": q_type,
        "question_type": q_type,
        "answerMode": q_answer_mode,
        "answer_mode": q_answer_mode,
        "examStandard": q_exam_std,
        "exam_standard": q_exam_std,
        "sectionId": q.get("sectionId") or q.get("section_id"),
        "section_id": q.get("sectionId") or q.get("section_id"),
        "sectionTitle": q.get("sectionTitle") or q.get("section_title"),
        "section_title": q.get("sectionTitle") or q.get("section_title"),
        "sectionOrder": q.get("sectionOrder") or q.get("section_order"),
        "section_order": q.get("sectionOrder") or q.get("section_order"),
        "statements": q.get("statements"),
        "passageData": q.get("passageData") or q.get("passage_data"),
        "passage_data": q.get("passageData") or q.get("passage_data"),
        "shortAnswer": clean_short,
        "short_answer": clean_short,
        "correctAnswerIds": normalized_c_ids,
        "correct_answer_ids": normalized_c_ids,
        "matchingPairs": q.get("matchingPairs") or q.get("matching_pairs"),
        "matching_pairs": q.get("matchingPairs") or q.get("matching_pairs"),
        "sampleAnswer": norm_sample_ans,
        "sample_answer": norm_sample_ans,
        "essayRubric": norm_rubric,
        "essay_rubric": norm_rubric,
        "options": normalized_options,
        "correctAnswerId": correct_id,
        "correct_answer_id": correct_id,
        "explanation": (
            str(q.get("explanation") or "").strip()
            or (str(norm_sample_ans or "").strip() if q_type == "ESSAY" else "")
            or "Căn cứ theo nội dung tài liệu trích xuất."
        ),
        "confidenceScore": 0 if is_fb_flag else conf,
        "confidence_score": 0 if is_fb_flag else conf,
        "isFallback": is_fb_flag,
        "is_fallback": is_fb_flag,
        "needsReview": eff_nr,
        "needs_review": eff_nr,
        "criticStatus": q.get("criticStatus") or q.get("critic_status"),
        "critic_status": q.get("criticStatus") or q.get("critic_status"),
        "criticNote": eff_critic_note,
        "critic_note": eff_critic_note,
        "status": "pending",
        "createdAt": datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    }
    return item
