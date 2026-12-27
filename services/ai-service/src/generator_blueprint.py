# -*- coding: utf-8 -*-
"""QuestionGenerator blueprint exam generation mixin."""
from __future__ import annotations
import asyncio, base64, contextvars, hashlib, io, json, os, re, sqlite3, sys, threading, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image
from google import genai
from google.genai import types
try:
    from .prompts import BLOOM_SYSTEM_PROMPT, detect_textbook_language, get_domain_system_prompt
    from .quality_guard import (build_batch_context_slices, escape_raw_json_latex, format_chunks_context,
                                repair_latex_control_chars, repair_question_strings, run_ai_critic_pass)
except ImportError:
    from src.prompts import BLOOM_SYSTEM_PROMPT, detect_textbook_language, get_domain_system_prompt
    from src.quality_guard import (build_batch_context_slices, escape_raw_json_latex, format_chunks_context,
                                  repair_latex_control_chars, repair_question_strings, run_ai_critic_pass)
try:
    from .quanta_v3.shared_runtime_store import (
        get_congested_models, get_generator_fallback_models, get_generator_model_map,
        get_model_timeouts, get_ram_cooldown_map, is_model_in_cooldown, record_gemini_error_cooldown)
except ImportError:
    try:
        from src.quanta_v3.shared_runtime_store import (
            get_congested_models, get_generator_fallback_models, get_generator_model_map,
            get_model_timeouts, get_ram_cooldown_map, is_model_in_cooldown, record_gemini_error_cooldown)
    except ImportError:
        from quanta_v3.shared_runtime_store import (
            get_congested_models, get_generator_fallback_models, get_generator_model_map,
            get_model_timeouts, get_ram_cooldown_map, is_model_in_cooldown, record_gemini_error_cooldown)
from .generator_blueprint_prompt import build_blueprint_section_prompt_fn

class _GeneratorBlueprintMixin:
    async def generate_questions_with_blueprint(
        self,
        chunks: List[Dict[str, Any]],
        blueprint: Dict[str, Any],
        document_id: str = "tb-001",
        chapter_name: str = "Nội dung trích xuất",
        textbook_name: str = "Tài liệu học liệu",
        images: Optional[List[Dict[str, Any]]] = None,
        pedagogical_prompt: Optional[str] = "",
        domain: Optional[str] = "auto",
        bloom_matrix: Optional[Dict[str, int]] = None,
        chunk_doc_map: Optional[Dict[str, Dict[str, Any]]] = None,
        doc_meta_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """Sinh câu hỏi AI theo cấu trúc đa phần (Exam Blueprint) kết hợp tỷ lệ nhận thức Bloom mặc định/theo phần."""
        sections = blueprint.get("sections") or []
        if not sections:
            return []

        default_ratios = (
            self._extract_bloom_ratios(bloom_matrix)
            or self._extract_bloom_ratios(blueprint.get("defaultBloomRatio") or blueprint.get("default_bloom_ratio"))
            or {"nhanBiet": 0.3, "thongHieu": 0.4, "vanDung": 0.2, "phanTich": 0.1}
        )

        context_str = "\n\n".join([
            f"[CHUNK_ID: {c.get('chunk_id') or c.get('chunkId') or c.get('id') or f'chunk-{i+1}'}] (Trang {c.get('page_number') or c.get('pageNumber', '?')})\n{c.get('text') or c.get('textSnippet') or c.get('text_snippet', '')}"
            for i, c in enumerate(chunks)
        ])

        all_images_meta: List[Dict[str, Any]] = []
        if images:
            for im in images:
                if self._is_usable_academic_image(im):
                    all_images_meta.append(im)
        for c in chunks:
            assoc = c.get("associated_images") or c.get("images") or []
            c_doc_id = str(c.get("document_id") or c.get("documentId") or document_id)
            if isinstance(assoc, list):
                for img_item in assoc:
                    if isinstance(img_item, dict) and self._is_usable_academic_image(img_item):
                        tagged = {**img_item, "document_id": img_item.get("document_id") or img_item.get("documentId") or c_doc_id}
                        if tagged not in all_images_meta:
                            all_images_meta.append(tagged)

        images_prompt_desc = ""
        loaded_pil_images: List[Image.Image] = []
        if all_images_meta:
            images_prompt_desc = "\n\nDANH SÁCH HÌNH ẢNH / SƠ ĐỒ / ĐỒ THỊ ĐÍNH KÈM TỪ GIÁO TRÌNH:\n"
            for idx, img_info in enumerate(all_images_meta):
                img_id = img_info.get("id") or img_info.get("image_id") or f"fig-{idx+1}"
                img_url = img_info.get("url") or img_info.get("image_url") or img_info.get("path") or f"/uploads/figures/{img_id}.png"
                img_caption = img_info.get("caption") or img_info.get("title") or f"Hình {idx+1}: Sơ đồ minh họa kiến thức"
                page = img_info.get("page_number") or img_info.get("pageNumber") or "?"
                images_prompt_desc += f"- [HÌNH VẼ #{idx+1}]: ID: '{img_id}' | Đường dẫn: '{img_url}' | Chú thích: '{img_caption}' (Trang {page})\n"
                pil_img = self._prepare_image_part(
                    img_info.get("data") or img_info.get("path") or img_info.get("image_path") or img_info.get("base64")
                )
                if pil_img:
                    loaded_pil_images.append(pil_img)

        guidance_text = ""
        if pedagogical_prompt and pedagogical_prompt.strip():
            guidance_text = f"\nCHỈ ĐẠO SƯ PHẠM ĐẶC BIỆT TỪ GIẢNG VIÊN:\n\"{pedagogical_prompt.strip()}\"\n"

        if not self.model:
            self._init_model()

        target_lang = detect_textbook_language(context_str, textbook_name, pedagogical_prompt or "")
        effective_system_prompt = get_domain_system_prompt(
            domain, context_str, textbook_name, language=target_lang, pedagogical_prompt=pedagogical_prompt or ""
        )
        lang_reminder = (
            "LANGUAGE REQUIREMENT: The textbook is in English. Write all questions and explanations strictly in academic English."
            if target_lang == "en"
            else "YÊU CẦU NGÔN NGỮ: Viết câu hỏi, các phương án/nhận định và giải thích bằng Tiếng Việt học thuật chuẩn xác."
        )

        all_raw_blueprint_questions: List[Dict[str, Any]] = []
        exam_standard = blueprint.get("examStandard") or blueprint.get("exam_standard") or "UNIVERSITY_ABCD"
        active_sections = [s for s in sections if int(s.get("totalQuestions") or s.get("total_questions") or 0) > 0]
        section_contexts = build_batch_context_slices(
            chunks, max(1, len(active_sections)), max_chars_per_batch=14000
        )
        active_sec_ptr = 0
        ai_sections_ok = 0

        for s_idx, sec in enumerate(sections):
            q_type = sec.get("questionType") or sec.get("question_type") or "SINGLE_CHOICE"
            explicit_mode = sec.get("answerMode") or sec.get("answer_mode")
            answer_mode = self._resolve_section_answer_mode(q_type, explicit_mode, exam_standard)
            count = int(sec.get("totalQuestions") or sec.get("total_questions") or 0)
            sec_id = sec.get("id") or f"sec-{s_idx+1}"
            sec_order = sec.get("order") or (s_idx + 1)
            sec_title = sec.get("title") or f"Phần {s_idx+1}"
            sec_instruction = sec.get("instruction") or ""
            sec_passage = sec.get("passageData") or sec.get("passage_data")
            sec_score = float(sec.get("scorePerQuestion") or sec.get("score_per_question") or 0.5)
            cloze_mode = bool(
                sec.get("clozeMode")
                or sec.get("cloze_mode")
                or any(k in f"{sec_title} {sec_instruction}".lower() for k in ("cloze", "đục lỗ", "chỗ trống", "điền từ vào đoạn"))
            )

            if count <= 0:
                continue

            sec_context_window = section_contexts[active_sec_ptr % len(section_contexts)]
            active_sec_ptr += 1

            type_spec, sec_bloom_spec, sec_ratios, sec_bloom_counts, _build_sec_prompt = build_blueprint_section_prompt_fn(
                q_type=q_type, answer_mode=answer_mode, count=count, sec_score=sec_score, sec=sec,
                default_ratios=default_ratios, textbook_name=textbook_name, sec_context_window=sec_context_window,
                images_prompt_desc=images_prompt_desc, guidance_text=guidance_text, sec_title=sec_title,
                sec_instruction=sec_instruction, lang_reminder=lang_reminder,
                extract_bloom_ratios=self._extract_bloom_ratios, allocate_bloom_counts=self._allocate_bloom_counts,
                target_lang=target_lang, cloze_mode=cloze_mode, sec_id=sec_id, sec_passage=sec_passage,
            )


            sec_questions: List[Dict[str, Any]] = []
            if self.model:
                # Nếu một phần có > 15 câu (VD 40 câu trắc nghiệm đơn trong đề 80 câu) và không phải GROUP_PASSAGE, chia batch nhỏ <= 15 câu
                if count > 15 and q_type != "GROUP_PASSAGE":
                    rem = count
                    batch_slices: List[int] = []
                    while rem > 0:
                        take = min(rem, 15)
                        batch_slices.append(take)
                        rem -= take

                    sem_bp = asyncio.Semaphore(3)
                    batch_ctx_slices = build_batch_context_slices(
                        chunks, len(batch_slices), max_chars_per_batch=14000
                    )

                    async def _run_bp_slice(b_idx: int, s_cnt: int) -> List[Dict[str, Any]]:
                        sl_bloom = self._allocate_bloom_counts(s_cnt, sec_ratios)
                        sl_desc = "\n".join(
                            f"- {lbl}: {sl_bloom[k]} câu"
                            for k, lbl in [
                                ("nhanBiet", "Nhận biết"),
                                ("thongHieu", "Thông hiểu"),
                                ("vanDung", "Vận dụng"),
                                ("phanTich", "Phân tích"),
                            ]
                            if sl_bloom[k] > 0
                        )
                        p_parts: List[Any] = [
                            effective_system_prompt,
                            _build_sec_prompt(s_cnt, sl_desc, ctx_override=batch_ctx_slices[b_idx]),
                        ]
                        if loaded_pil_images:
                            p_parts.extend(loaded_pil_images)
                        async with sem_bp:
                            r = await asyncio.to_thread(
                                self._generate_with_fallback,
                                contents=[{"role": "user", "parts": p_parts}],
                                generation_config={"response_mime_type": "application/json"},
                            )
                        parsed_sl = self._parse_json_safely(r.text)
                        qs = parsed_sl.get("questions", [])
                        return qs[:s_cnt] if isinstance(qs, list) else []

                    try:
                        sl_results = await asyncio.gather(*[_run_bp_slice(b_i, c_sl) for b_i, c_sl in enumerate(batch_slices)], return_exceptions=True)
                        for res in sl_results:
                            if isinstance(res, list):
                                sec_questions.extend(res)
                    except Exception as call_err:
                        print(f"[AI-SERVICE] Lỗi chia batch Blueprint {sec_title}: {call_err}")
                else:
                    try:
                        parts: List[Any] = [effective_system_prompt, _build_sec_prompt(count, sec_bloom_spec)]
                        if loaded_pil_images:
                            parts.extend(loaded_pil_images)
                        resp = await asyncio.to_thread(
                            self._generate_with_fallback,
                            contents=[{"role": "user", "parts": parts}],
                            generation_config={"response_mime_type": "application/json"}
                        )
                        parsed = self._parse_json_safely(resp.text)
                        raw_qs = parsed.get("questions", [])
                        if isinstance(raw_qs, list) and len(raw_qs) > 0:
                            sec_questions = raw_qs[:count]
                    except Exception as call_err:
                        print(f"[AI-SERVICE] Gọi Gemini cho phần {sec_title}: {call_err}, dùng fallback...")

                # Bù tự động tối đa 2 lượt nếu batch chính bị cắt cụt/thiếu câu (không để hụt 1/6 câu im lặng)
                retry_round = 0
                while q_type != "GROUP_PASSAGE" and len(sec_questions) < count and retry_round < 2:
                    retry_round += 1
                    missing_cnt = count - len(sec_questions)
                    existing_stems = [
                        str(q.get("question") or "")[:100].strip()
                        for q in sec_questions
                        if isinstance(q, dict) and q.get("question")
                    ]
                    avoid_hint = (
                        "\nTRÁNH TRÙNG LẶP VỚI CÁC CÂU ĐÃ SINH:\n- " + "\n- ".join(existing_stems[:12])
                        if existing_stems
                        else ""
                    )
                    missing_bloom = self._allocate_bloom_counts(missing_cnt, sec_ratios)
                    missing_bloom_desc = "\n".join(
                        f"- {lbl}: {missing_bloom[k]} câu"
                        for k, lbl in [
                            ("nhanBiet", "Nhận biết"),
                            ("thongHieu", "Thông hiểu"),
                            ("vanDung", "Vận dụng"),
                            ("phanTich", "Phân tích"),
                        ]
                        if missing_bloom[k] > 0
                    ) or f"- Phân bổ hợp lý cho {missing_cnt} câu"
                    retry_ctx = section_contexts[(active_sec_ptr + retry_round - 1) % len(section_contexts)]
                    retry_prompt = _build_sec_prompt(missing_cnt, missing_bloom_desc, ctx_override=retry_ctx) + avoid_hint
                    try:
                        retry_parts: List[Any] = [effective_system_prompt, retry_prompt]
                        if loaded_pil_images:
                            retry_parts.extend(loaded_pil_images)
                        retry_resp = await asyncio.to_thread(
                            self._generate_with_fallback,
                            contents=[{"role": "user", "parts": retry_parts}],
                            generation_config={"response_mime_type": "application/json"},
                        )
                        retry_parsed = self._parse_json_safely(retry_resp.text)
                        retry_qs = retry_parsed.get("questions", [])
                        if isinstance(retry_qs, list) and retry_qs:
                            seen_norm = {re.sub(r"\s+", " ", s.lower()) for s in existing_stems}
                            for rq in retry_qs:
                                if len(sec_questions) >= count:
                                    break
                                if not isinstance(rq, dict):
                                    continue
                                rstem = re.sub(r"\s+", " ", str(rq.get("question") or "").lower())[:100].strip()
                                if rstem and rstem in seen_norm:
                                    continue
                                if rstem:
                                    seen_norm.add(rstem)
                                sec_questions.append(rq)
                    except Exception as retry_err:
                        print(f"[AI-SERVICE] Lượt bù phần {sec_title} (#{retry_round}) lỗi: {retry_err}")
                        break

            if sec_questions:
                ai_sections_ok += 1
            else:
                sec_questions = self._generate_blueprint_fallback_section(
                    q_type=q_type,
                    count=count,
                    sec_id=sec_id,
                    sec_title=sec_title,
                    sec_passage=sec_passage,
                    chunks=chunks,
                    textbook_name=textbook_name,
                    chapter_name=chapter_name,
                    cloze_mode=cloze_mode,
                    answer_mode=answer_mode,
                    exam_standard=exam_standard,
                )

            for q in sec_questions:
                q["sectionId"] = sec_id
                q["section_id"] = sec_id
                q["sectionTitle"] = sec_title
                q["section_title"] = sec_title
                q["sectionOrder"] = sec_order
                q["section_order"] = sec_order
                q["questionType"] = q_type
                q["question_type"] = q_type
                q["answerMode"] = answer_mode
                q["answer_mode"] = answer_mode
                q["examStandard"] = exam_standard
                q["exam_standard"] = exam_standard
                if sec_passage and not q.get("passageData"):
                    q["passageData"] = sec_passage
                    q["passage_data"] = sec_passage
                if cloze_mode and isinstance(q.get("passageData"), dict):
                    q["passageData"]["isCloze"] = True
                    q["passage_data"] = q["passageData"]

            all_raw_blueprint_questions.extend(sec_questions)

        if ai_sections_ok == 0 and all_raw_blueprint_questions:
            raise RuntimeError(
                "Mô hình Gemini AI không phản hồi hoặc quá tải ở toàn bộ các phần trong cấu trúc đề. "
                "Hệ thống từ chối chèn câu hỏi mẫu giả — vui lòng thử sinh lại sau giây lát."
            )

        normalized_bp = self._normalize_questions(
            raw_list=all_raw_blueprint_questions,
            chunks=chunks,
            document_id=document_id,
            chapter_name=chapter_name,
            textbook_name=textbook_name,
            images_meta=all_images_meta,
            expected_total=len(all_raw_blueprint_questions),
            bloom_matrix=bloom_matrix,
            is_blueprint=True,
            target_lang=target_lang,
            chunk_doc_map=chunk_doc_map,
            doc_meta_map=doc_meta_map,
        )
        verified_bp, critic_audit = await run_ai_critic_pass(
            normalized_bp,
            generate_fn=self._generate_with_fallback,
            parse_json_fn=self._parse_json_safely,
        )
        critic_audit["fallbackCount"] = sum(1 for q in verified_bp if q.get("isFallback"))
        self._set_run_critic_audit(critic_audit)
        return verified_bp
