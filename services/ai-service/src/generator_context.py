# -*- coding: utf-8 -*-
"""QuestionGenerator context-based generation mixin."""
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

def _select_slice_pil_images(
    ctx_text: str,
    chunks: List[Dict[str, Any]],
    image_entries: List[Tuple[Dict[str, Any], Image.Image]],
    max_images: int = 6,
) -> List[Image.Image]:
    """Select images belonging to chunks/pages inside ctx_text, capped to avoid bloated uploads."""
    if not image_entries:
        return []
    if len(image_entries) <= max_images and not ctx_text:
        return [im for _, im in image_entries]
    slice_cids = {s.strip() for s in re.findall(r"\[CHUNK_ID:\s*([^\]]+)\]", ctx_text or "") if s.strip()}
    slice_pages = {s.strip() for s in re.findall(r"\(Trang\s+(\d+)(?:\s*[-–—][^)]*)?\)", ctx_text or "") if s.strip()}
    allowed_keys = set()
    slice_doc_pages = set()
    for ch in chunks:
        cid = str(ch.get("chunk_id") or ch.get("chunkId") or ch.get("id") or "").strip()
        pg = str(ch.get("page_number") or ch.get("pageNumber") or "").strip()
        cdoc = str(ch.get("document_id") or ch.get("documentId") or "").strip()
        if (slice_cids and cid in slice_cids) or (not slice_cids and slice_pages and pg in slice_pages):
            if pg:
                slice_doc_pages.add((cdoc, pg))
            for im in (ch.get("associated_images") or ch.get("images") or []):
                if isinstance(im, dict):
                    k = str(im.get("url") or im.get("image_url") or im.get("id") or im.get("image_id") or "")
                    if k:
                        allowed_keys.add(k)
    matched: List[Image.Image] = []
    for meta, pil_img in image_entries:
        mk = str(meta.get("url") or meta.get("image_url") or meta.get("id") or meta.get("image_id") or "")
        mp = str(meta.get("page_number") or meta.get("pageNumber") or "").strip()
        mdoc = str(meta.get("document_id") or meta.get("documentId") or "").strip()
        if (mk and mk in allowed_keys) or ((mdoc, mp) in slice_doc_pages) or (not mdoc and not slice_cids and slice_pages and mp in slice_pages):
            matched.append(pil_img)
            if len(matched) >= max_images:
                break
    return matched


class _GeneratorContextMixin:
    async def generate_questions_from_context(
        self,
        chunks: List[Dict[str, Any]],
        bloom_matrix: Dict[str, int],
        document_id: str = "tb-001",
        chapter_name: str = "Nội dung trích xuất",
        textbook_name: str = "Tài liệu học liệu",
        images: Optional[List[Dict[str, Any]]] = None,
        pedagogical_prompt: Optional[str] = "",
        domain: Optional[str] = "auto",
        blueprint: Optional[Dict[str, Any]] = None,
        chunk_doc_map: Optional[Dict[str, Dict[str, Any]]] = None,
        doc_meta_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Sinh danh sách câu hỏi trắc nghiệm Đa phương thức:
        - Bám sát ma trận nhận thức Bloom hoặc Exam Blueprint
        - Tiếp nhận cả khối Text ngữ cảnh và Hình ảnh sơ đồ / đồ thị học liệu
        - Tự động chuẩn hóa công thức dạng LaTeX ($...$)
        - Hỗ trợ định hướng sư phạm tự do (pedagogical_prompt)
        - Tự động chạy song song (Parallel Batching) qua asyncio.gather để tăng tốc sinh đề
        """
        if not chunks:
            raise RuntimeError(f"Tài liệu '{textbook_name}' không có ngữ cảnh văn bản hợp lệ để sinh câu hỏi.")

        # [SCRUM-145] Chỉ sinh câu hỏi theo Exam Blueprint nếu blueprint thực sự tùy biến đa phần,
        # tránh trường hợp Blueprint mặc định 10 câu ghi đè lên yêu cầu ma trận Bloom (ví dụ 80 câu)
        is_custom_bp = bool(
            blueprint and blueprint.get("sections") and (
                blueprint.get("isCustom") or 
                blueprint.get("is_custom") or 
                len(blueprint.get("sections", [])) > 1 or
                any(s.get("questionType") != "SINGLE_CHOICE" for s in blueprint.get("sections", []))
            )
        )
        if is_custom_bp and any(int(s.get("totalQuestions") or s.get("total_questions") or 0) > 0 for s in blueprint.get("sections", [])):
            return await self.generate_questions_with_blueprint(
                chunks=chunks,
                blueprint=blueprint,
                document_id=document_id,
                chapter_name=chapter_name,
                textbook_name=textbook_name,
                images=images,
                pedagogical_prompt=pedagogical_prompt,
                domain=domain,
                bloom_matrix=bloom_matrix,
                chunk_doc_map=chunk_doc_map,
                doc_meta_map=doc_meta_map,
            )

        # Đọc chính xác ma trận Bloom, tránh lỗi '0 or default' làm sai lệch số lượng
        def _get_matrix_val(*keys: str, default: int = 0) -> int:
            for k in keys:
                if k in bloom_matrix and bloom_matrix[k] is not None:
                    try:
                        return int(bloom_matrix[k])
                    except (ValueError, TypeError):
                        pass
            return default

        req_nhan_biet = _get_matrix_val("nhanBiet", "nhan_biet", default=4)
        req_thong_hieu = _get_matrix_val("thongHieu", "thong_hieu", default=4)
        req_van_dung = _get_matrix_val("vanDung", "van_dung", default=2)
        req_phan_tich = _get_matrix_val("phanTich", "phan_tich", default=0)
        total_questions = req_nhan_biet + req_thong_hieu + req_van_dung + req_phan_tich
        if total_questions <= 0:
            req_nhan_biet, req_thong_hieu, req_van_dung, req_phan_tich = 4, 4, 2, 0
            total_questions = 10

        target_matrix_clean = {
            "nhanBiet": req_nhan_biet,
            "thongHieu": req_thong_hieu,
            "vanDung": req_van_dung,
            "phanTich": req_phan_tich
        }

        # 1. Chuẩn bị context text từ các chunks thực tế của tài liệu
        context_str = "\n\n".join([
            f"[CHUNK_ID: {c.get('chunk_id') or c.get('chunkId') or c.get('id') or f'chunk-{i+1}'}] (Trang {c.get('page_number') or c.get('pageNumber', '?')})\n{c.get('text') or c.get('textSnippet') or c.get('text_snippet', '')}"
            for i, c in enumerate(chunks)
        ])

        # 2. Tập hợp danh sách ảnh từ cả tham số images và các chunks đính kèm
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
        loaded_image_entries: List[Tuple[Dict[str, Any], Image.Image]] = []
        if all_images_meta:
            images_prompt_desc = "\n\nDANH SÁCH HÌNH ẢNH / SƠ ĐỒ / ĐỒ THỊ ĐÍNH KÈM TỪ GIÁO TRÌNH:\n"
            for idx, img_info in enumerate(all_images_meta):
                img_id = img_info.get("id") or img_info.get("image_id") or f"fig-{idx+1}"
                img_url = img_info.get("url") or img_info.get("image_url") or img_info.get("path") or f"/uploads/figures/{img_id}.png"
                img_caption = img_info.get("caption") or img_info.get("title") or f"Hình {idx+1}: Sơ đồ minh họa kiến thức"
                page = img_info.get("page_number") or img_info.get("pageNumber") or "?"
                images_prompt_desc += f"- [HÌNH VẼ #{idx+1}]: ID: '{img_id}' | Đường dẫn: '{img_url}' | Chú thích: '{img_caption}' (Trang {page})\n"

                # Nạp ảnh dạng PIL để truyền vào Gemini Vision
                pil_img = self._prepare_image_part(
                    img_info.get("data") or img_info.get("path") or img_info.get("image_path") or img_info.get("base64")
                )
                if pil_img:
                    loaded_pil_images.append(pil_img)
                    loaded_image_entries.append((img_info, pil_img))

        # Định hướng sư phạm bổ sung từ thầy cô
        guidance_text = ""
        if pedagogical_prompt and pedagogical_prompt.strip():
            guidance_text = f"""
CHỈ ĐẠO SƯ PHẠM ĐẶC BIỆT TỪ GIẢNG VIÊN (BẮT BUỘC TUÂN THỦ NGHIÊM NGẶT):
"{pedagogical_prompt.strip()}"
Hãy vận dụng chỉ đạo trên để định hướng chủ đề câu hỏi, bối cảnh thực tế và cấu trúc câu hỏi.
"""

        # Nếu chưa có model, thử khởi tạo lại
        if not self.model:
            self._init_model()

        if not self.model:
            raise RuntimeError("Chưa khởi tạo được mô hình Gemini AI. Vui lòng kiểm tra khóa API.")

        # Thiết lập System Prompt chuyên biệt theo lĩnh vực và tự động đồng bộ ngôn ngữ với giáo trình
        target_lang = detect_textbook_language(context_str, textbook_name, pedagogical_prompt or "")
        effective_system_prompt = get_domain_system_prompt(
            domain, context_str, textbook_name, language=target_lang, pedagogical_prompt=pedagogical_prompt or ""
        )
        lang_reminder = (
            "5. LANGUAGE REQUIREMENT (STRICT): The source textbook is in ENGLISH. Write ALL questions, all 4 options (A, B, C, D), explanations, and image captions strictly in academic ENGLISH. Do NOT translate them into Vietnamese."
            if target_lang == "en"
            else "5. YÊU CẦU NGÔN NGỮ: Giáo trình nguồn bằng Tiếng Việt. Viết câu hỏi, 4 phương án và giải thích bằng Tiếng Việt học thuật chuẩn xác."
        )

        # Helper tạo prompt cho từng slice/batch
        def _build_batch_prompt(matrix_desc: str, target_count: int, ctx_override: Optional[str] = None) -> str:
            return f"""
NGỮ CẢNH HỌC LIỆU TỪ TÀI LIỆU '{textbook_name}':
{ctx_override or format_chunks_context(chunks, max_chars=18000)}
{images_prompt_desc}
{guidance_text}

YÊU CẦU MA TRẬN ĐỀ THI CHO ĐỢT NÀY:
{matrix_desc}

YÊU CẦU SỐ LƯỢNG NGHIÊM NGẶT (KHÔNG ĐƯỢC SAI LỆCH):
- Bạn BẮT BUỘC phải sinh CHÍNH XÁC đúng {target_count} câu hỏi trắc nghiệm.
- TUYỆT ĐỐI KHÔNG sinh thừa (không sinh {target_count+1} hay nhiều hơn) và TUYỆT ĐỐI KHÔNG sinh thiếu.
- Danh sách 'questions' trong JSON kết quả phải có ĐÚNG {target_count} phần tử.

LƯU Ý QUAN TRỌNG:
1. Toàn bộ câu hỏi, phương án và giải thích PHẢI BÁM SÁT 100% ngữ cảnh học liệu ở trên.
2. Với các câu hỏi Toán, Vật lý, Kỹ thuật có công thức, BẮT BUỘC dùng định dạng LaTeX ($...$). Trong JSON, hãy escape các dấu gạch chéo ngược (ví dụ: \\frac, \\sum, \\alpha) để đảm bảo chuỗi JSON hợp lệ.
3. Nếu có hình ảnh đính kèm, hãy ưu tiên thiết kế câu hỏi khai thác thông tin từ hình (gán has_image: true, image_url và image_caption tương ứng).
4. Trả về đúng định dạng JSON có khóa "questions".
{lang_reminder}
"""

        # ─── TĂNG TỐC ĐỘ & CHỐNG TIMEOUT: Gộp đề <= 10 câu vào 1 batch; > 10 câu chia sub-tasks song song <= 12 câu/lượt ───
        if total_questions > 10:
            sub_tasks_matrix = []

            def _add_sub_tasks(level_name: str, count: int):
                if count <= 0:
                    return
                max_sub = 12
                rem = count
                while rem > 0:
                    take = min(rem, max_sub)
                    sub_tasks_matrix.append((f"- {level_name}: chính xác {take} câu", take))
                    rem -= take

            _add_sub_tasks("Nhận biết", req_nhan_biet)
            _add_sub_tasks("Thông hiểu", req_thong_hieu)
            _add_sub_tasks("Vận dụng", req_van_dung)
            _add_sub_tasks("Phân tích", req_phan_tich)

            sub_sem = asyncio.Semaphore(6)
            std_ctx_slices = build_batch_context_slices(
                chunks, len(sub_tasks_matrix), max_chars_per_batch=14000
            )

            async def _run_sub_batch(b_idx: int, matrix_desc: str, target_count: int) -> List[Dict[str, Any]]:
                b_ctx = std_ctx_slices[b_idx]
                b_prompt = _build_batch_prompt(matrix_desc, target_count, ctx_override=b_ctx)
                b_parts: List[Any] = [effective_system_prompt, b_prompt]
                batch_imgs = _select_slice_pil_images(b_ctx, chunks, loaded_image_entries, max_images=6)
                if batch_imgs:
                    b_parts.extend(batch_imgs)
                async with sub_sem:
                    resp = await asyncio.to_thread(
                        self._generate_with_fallback,
                        contents=[{"role": "user", "parts": b_parts}],
                        generation_config={"response_mime_type": "application/json"}
                    )
                parsed = self._parse_json_safely(resp.text)
                batch_qs = parsed.get("questions", [])
                if isinstance(batch_qs, list) and len(batch_qs) > target_count:
                    batch_qs = batch_qs[:target_count]
                return batch_qs

            try:
                batch_results = await asyncio.gather(*[_run_sub_batch(i_b, m, cnt) for i_b, (m, cnt) in enumerate(sub_tasks_matrix)], return_exceptions=True)
                gathered_questions = []
                for res in batch_results:
                    if isinstance(res, list):
                        gathered_questions.extend(res)
                if gathered_questions:
                    normalized_std = self._normalize_questions(
                        gathered_questions,
                        chunks,
                        document_id,
                        chapter_name,
                        textbook_name,
                        all_images_meta,
                        expected_total=total_questions,
                        bloom_matrix=target_matrix_clean,
                        target_lang=target_lang,
                        chunk_doc_map=chunk_doc_map,
                        doc_meta_map=doc_meta_map,
                    )
                    verified_std, critic_audit = await run_ai_critic_pass(
                        normalized_std,
                        generate_fn=self._generate_with_fallback,
                        parse_json_fn=self._parse_json_safely,
                    )
                    critic_audit["fallbackCount"] = sum(1 for q in verified_std if q.get("isFallback"))
                    self._set_run_critic_audit(critic_audit)
                    return verified_std
            except Exception as e:
                print(f"[AI GENERATOR] Warning in parallel batch: {e}, falling back to single batch.")

        # Fallback hoặc khi số câu hỏi <= 4: Chạy 1 batch tổng
        full_matrix_desc = f"""- Nhận biết: chính xác {req_nhan_biet} câu
- Thông hiểu: chính xác {req_thong_hieu} câu
- Vận dụng: chính xác {req_van_dung} câu
- Phân tích: chính xác {req_phan_tich} câu"""
        user_prompt = _build_batch_prompt(full_matrix_desc, total_questions)

        try:
            parts: List[Any] = [effective_system_prompt, user_prompt]
            single_imgs = _select_slice_pil_images(context_str, chunks, loaded_image_entries, max_images=6)
            if single_imgs:
                parts.extend(single_imgs)

            response = await asyncio.to_thread(
                self._generate_with_fallback,
                contents=[{"role": "user", "parts": parts}],
                generation_config={"response_mime_type": "application/json"}
            )
            parsed = self._parse_json_safely(response.text)
            raw_questions = parsed.get("questions", [])
            if not raw_questions:
                raise RuntimeError("Mô hình AI phản hồi rỗng hoặc không có câu hỏi hợp lệ trong JSON.")

            normalized_single = self._normalize_questions(
                raw_questions,
                chunks,
                document_id,
                chapter_name,
                textbook_name,
                all_images_meta,
                expected_total=total_questions,
                bloom_matrix=target_matrix_clean,
                target_lang=target_lang,
                chunk_doc_map=chunk_doc_map,
                doc_meta_map=doc_meta_map,
            )
            verified_single, critic_audit = await run_ai_critic_pass(
                normalized_single,
                generate_fn=self._generate_with_fallback,
                parse_json_fn=self._parse_json_safely,
            )
            critic_audit["fallbackCount"] = sum(1 for q in verified_single if q.get("isFallback"))
            self._set_run_critic_audit(critic_audit)
            return verified_single
        except Exception as exc:
            raise RuntimeError(f"Lỗi khi gọi mô hình Gemini AI: {str(exc)}")
