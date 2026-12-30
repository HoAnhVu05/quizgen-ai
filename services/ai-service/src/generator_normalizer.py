# -*- coding: utf-8 -*-
"""QuestionGenerator output normalizer mixin."""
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
from .generator_norm_item import _build_normalized_question_item
from .generator_norm_tail import enforce_normalized_question_totals

class _GeneratorNormalizerMixin:
    def _normalize_questions(
        self,
        raw_list: List[Dict[str, Any]],
        chunks: List[Dict[str, Any]],
        document_id: str,
        chapter_name: str,
        textbook_name: str = "",
        images_meta: Optional[List[Dict[str, Any]]] = None,
        expected_total: Optional[int] = None,
        bloom_matrix: Optional[Dict[str, int]] = None,
        is_blueprint: bool = False,
        target_lang: Optional[str] = None,
        chunk_doc_map: Optional[Dict[str, Dict[str, Any]]] = None,
        doc_meta_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """Bổ sung đầy đủ các trường tương thích kép camelCase và snake_case cho Frontend & Database"""
        if not target_lang:
            sample_ctx = "\n".join(
                str(c.get("text") or c.get("textSnippet") or c.get("text_snippet") or "")[:400]
                for c in (chunks or [])[:8]
            )
            target_lang = detect_textbook_language(sample_ctx, textbook_name or "")
        normalized = []
        raw_default_cid = (
            chunks[0].get("chunk_id") or chunks[0].get("chunkId") or chunks[0].get("id")
            if chunks else None
        )
        default_chunk_id = (
            str(raw_default_cid).strip()
            if raw_default_cid and str(raw_default_cid).strip().lower() not in ("none", "null", "")
            else "chunk-1"
        )
        default_page = chunks[0].get("page_number") or chunks[0].get("pageNumber", 1) if chunks else 1
        chunks_by_id: Dict[str, Dict[str, Any]] = {}
        for c_item in (chunks or []):
            c_key = str(c_item.get("chunk_id") or c_item.get("chunkId") or c_item.get("id") or "").strip()
            if c_key:
                chunks_by_id[c_key] = c_item
        precomputed_usable_images: List[Dict[str, Any]] = [
            im for im in (images_meta or []) if self._is_usable_academic_image(im)
        ]
        assigned_image_urls = set()

        for idx, q in enumerate(raw_list):
            q_id = f"q-{int(time.time()*1000) % 1000000}-{idx+1}"
            raw_q_cid = q.get("source_chunk_id") or q.get("sourceChunkId")
            chunk_id = (
                str(raw_q_cid).strip()
                if raw_q_cid and str(raw_q_cid).strip().lower() not in ("none", "null", "")
                else default_chunk_id
            )
            matched_chunk = chunks_by_id.get(chunk_id) or (chunks[idx % len(chunks)] if chunks else None)
            if matched_chunk:
                m_cid = matched_chunk.get("chunk_id") or matched_chunk.get("chunkId") or matched_chunk.get("id")
                if m_cid and chunk_id == default_chunk_id:
                    chunk_id = str(m_cid)
            mapped_doc_info = (chunk_doc_map or {}).get(chunk_id) or {}
            q_doc_id = str(
                mapped_doc_info.get("documentId")
                or (matched_chunk.get("document_id") or matched_chunk.get("documentId") if matched_chunk else None)
                or document_id
            )
            q_doc_meta = (doc_meta_map or {}).get(q_doc_id) or {}
            q_textbook_name = str(
                mapped_doc_info.get("textbookName")
                or q_doc_meta.get("name")
                or (matched_chunk.get("textbook_name") or matched_chunk.get("textbookName") if matched_chunk else None)
                or textbook_name
                or "Tài liệu học phần"
            )
            q_chapter = str(
                (matched_chunk.get("chapter") or matched_chunk.get("chapter_name") if matched_chunk else None)
                or chapter_name
            )
            page_num = (
                q.get("page_number")
                or q.get("pageNumber")
                or (matched_chunk.get("page_number") or matched_chunk.get("pageNumber") if matched_chunk else None)
                or default_page
            )
            raw_evidence = (
                q.get("sourceEvidence")
                or q.get("source_evidence")
                or (matched_chunk.get("text") or matched_chunk.get("textSnippet") or matched_chunk.get("text_snippet") if matched_chunk else "")
                or ""
            )
            clean_evidence = repair_latex_control_chars(str(raw_evidence).strip())
            try:
                doc_src_dir = str(Path(__file__).resolve().parent.parent.parent / "document-service" / "src")
                if doc_src_dir not in sys.path:
                    sys.path.insert(0, doc_src_dir)
                from font_engine import UniversalFontEngine
                clean_evidence = UniversalFontEngine.normalize_vietnamese_text(clean_evidence)
            except Exception:
                pass
            clean_evidence = re.sub(r"(?:\.\s*){5,}", " … ", clean_evidence)[:750].strip()
            bloom = q.get("bloom_level") or q.get("bloomLevel") or "Nhận biết"
            correct_id = q.get("correct_answer_id") or q.get("correctAnswerId") or "opt-a"
            conf = q.get("confidence_score") or q.get("confidenceScore") or 95
            q_text = q.get("question", "Nội dung câu hỏi trắc nghiệm")

            # Xử lý trường thông tin Hình ảnh Đa phương thức và thẩm định chống ảnh ảo (Anti-hallucination)
            raw_has_img = bool(q.get("has_image") or q.get("hasImage") or q.get("image_url") or q.get("imageUrl"))
            raw_img_url = q.get("image_url") or q.get("imageUrl") or None
            img_caption = q.get("image_caption") or q.get("imageCaption") or None

            has_img = False
            img_url = None

            # Helper kiểm tra URL ảnh có thực sự tồn tại và hợp lệ không
            def _validate_image(url_cand: Optional[str]) -> bool:
                if not url_cand or not isinstance(url_cand, str):
                    return False
                u = url_cand.strip()
                if not u:
                    return False
                # 1. Base64 data URI
                if u.startswith("data:image/") and ";base64," in u:
                    return True
                # 2. HTTP/HTTPS hợp lệ
                if u.startswith("http://") or u.startswith("https://"):
                    return True
                # 3. Lọc bỏ chuỗi text thô không phải URL
                if u.startswith("Hình ") or u.startswith("Figure ") or (":" in u and not u.startswith("http")):
                    return False

                # 4. Kiểm tra tệp vật lý trên đĩa
                fname = os.path.basename(u.split("?")[0])
                base_d = Path(__file__).resolve().parent.parent.parent / "document-service" / "data"
                stem = Path(fname).stem
                cands = [
                    base_d / "extracted_images" / fname,
                    base_d / "question_attachments" / fname,
                    base_d / "forum_attachments" / fname,
                    base_d / "uploads" / fname,
                ]
                for ext in [".png", ".jpg", ".jpeg", ".webp", ".svg"]:
                    cands.append(base_d / "extracted_images" / f"{stem}{ext}")
                    cands.append(base_d / "question_attachments" / f"{stem}{ext}")

                if any(cf.exists() and cf.is_file() for cf in cands):
                    return True
                if os.path.exists(u) and os.path.isfile(u):
                    return True
                # 5. Trong môi trường Docker container tách biệt, chấp nhận đường dẫn API ảnh hợp lệ từ document-service
                if u.startswith("/api/v1/documents/images/") or u.startswith("/documents/images/") or u.startswith("/images/"):
                    return True
                return False

            # Lập chỉ mục URL -> metadata từ danh sách ảnh đã tiền lọc O(1) theo document_id
            images_by_url: Dict[str, Dict[str, Any]] = {}
            usable_images_meta: List[Dict[str, Any]] = []
            for im in precomputed_usable_images:
                im_doc_id = str(im.get("document_id") or im.get("documentId") or "").strip()
                if im_doc_id and q_doc_id and im_doc_id != q_doc_id:
                    continue
                usable_images_meta.append(im)
                u_key = im.get("url") or im.get("image_url") or im.get("path")
                if u_key:
                    images_by_url[str(u_key)] = im

            if raw_has_img:
                candidate_url = None
                candidate_caption = img_caption
                q_page_int = int(page_num) if str(page_num).isdigit() else None
                raw_url_s = str(raw_img_url or "").strip()
                is_data_uri = raw_url_s.startswith("data:image/") and ";base64," in raw_url_s
                if raw_url_s and (is_data_uri or (raw_url_s in images_by_url) or (not precomputed_usable_images and _validate_image(raw_url_s))):
                    if not is_data_uri and not precomputed_usable_images and (raw_url_s.startswith("http://") or raw_url_s.startswith("https://") or raw_url_s.startswith("/api/v1/documents/images/")):
                        candidate_url = None
                    elif _validate_image(raw_url_s) and self._is_usable_academic_image({"url": raw_url_s, "caption": img_caption or ""}):
                        meta_match = images_by_url.get(raw_url_s)
                        img_pg = meta_match.get("page_number") or meta_match.get("page") if meta_match else None
                        if q_page_int is not None and img_pg is not None and abs(int(img_pg) - q_page_int) > 4:
                            candidate_url = None
                        else:
                            candidate_url = raw_url_s
                elif usable_images_meta:
                    # CHỈ ghép ảnh cùng trang hoặc lân cận ±1 trang nếu câu hỏi thực sự đề cập tới hình vẽ/sơ đồ
                    has_visual_cue = any(
                        kw in f"{q_text} {img_caption or ''}".lower()
                        for kw in ("hình ", "sơ đồ", "đồ thị", "biểu đồ", "bảng ", "figure", "diagram", "chart", "graph", "illustration", "image")
                    )
                    unassigned_imgs = [
                        im for im in usable_images_meta
                        if (im.get("url") or im.get("image_url") or im.get("path")) not in assigned_image_urls
                    ]
                    if has_visual_cue and unassigned_imgs and q_page_int is not None:
                        near_imgs = [
                            im for im in unassigned_imgs
                            if (im.get("page_number") or im.get("page")) is not None
                            and abs(int(im.get("page_number") or im.get("page")) - q_page_int) <= 1
                        ]
                        if near_imgs:
                            first_img = near_imgs[0]
                            candidate_url = first_img.get("url") or first_img.get("image_url") or first_img.get("path")
                            candidate_caption = candidate_caption or first_img.get("caption") or first_img.get("title")
                elif img_caption or "hình " in q_text.lower() or "sơ đồ" in q_text.lower():
                    if raw_img_url and "/" in raw_img_url and _validate_image(raw_img_url):
                        candidate_url = raw_img_url
                        candidate_caption = candidate_caption or ("Illustration" if target_lang != "vi" else "Sơ đồ minh họa kiến thức")

                # Chống trùng lặp: Nếu ảnh này đã được gán cho câu trước đó thì không gán lặp lại
                if candidate_url:
                    if candidate_url in assigned_image_urls:
                        has_img = False
                        img_url = None
                        img_caption = None
                    else:
                        has_img = True
                        img_url = candidate_url
                        img_caption = candidate_caption
                        assigned_image_urls.add(candidate_url)
                else:
                    has_img = False
                    img_url = None
                    img_caption = None

            # Chuẩn hóa danh sách lựa chọn options (A, B, C, D)
            raw_options = q.get("options")
            normalized_options = []
            opt_labels = ["A", "B", "C", "D", "E", "F"]

            if isinstance(raw_options, dict):
                for opt_k, opt_v in raw_options.items():
                    opt_lbl = str(opt_k).strip().upper()
                    clean_lbl = opt_lbl[-1] if opt_lbl and opt_lbl[-1] in "ABCDEF" else opt_lbl
                    normalized_options.append({
                        "id": f"opt-{clean_lbl.lower()}",
                        "label": clean_lbl,
                        "text": str(opt_v).strip()
                    })
            elif isinstance(raw_options, list) and raw_options:
                for opt_idx, opt_item in enumerate(raw_options):
                    if isinstance(opt_item, str):
                        clean_text = opt_item.strip()
                        lbl = opt_labels[opt_idx] if opt_idx < len(opt_labels) else str(opt_idx + 1)
                        m_prefix = re.match(r"^([A-F])[\.\:\)]\s*(.*)$", clean_text, re.IGNORECASE)
                        if m_prefix:
                            lbl = m_prefix.group(1).upper()
                            clean_text = m_prefix.group(2).strip()
                        normalized_options.append({
                            "id": f"opt-{lbl.lower()}",
                            "label": lbl,
                            "text": clean_text
                        })
                    elif isinstance(opt_item, dict):
                        lbl = opt_item.get("label") or (opt_labels[opt_idx] if opt_idx < len(opt_labels) else str(opt_idx + 1))
                        lbl_str = str(lbl).strip().upper()
                        raw_txt = str(opt_item.get("text") or opt_item.get("content") or "").strip()
                        if opt_idx >= 4 and not raw_txt:
                            continue
                        opt_id = opt_item.get("id") or f"opt-{lbl_str.lower()}"
                        opt_txt = raw_txt or f"Phương án {lbl_str}"
                        m_prefix = re.match(r"^([A-F])[\.\:\)]\s*(.*)$", opt_txt, re.IGNORECASE)
                        if m_prefix and m_prefix.group(1).upper() == lbl_str:
                            opt_txt = m_prefix.group(2).strip()
                        normalized_options.append({
                            "id": str(opt_id),
                            "label": lbl_str,
                            "text": str(opt_txt).strip()
                        })

            item = _build_normalized_question_item(bloom, chunk_id, clean_evidence, conf, correct_id, has_img, idx, img_caption, img_url, normalized, normalized_options, opt_labels, page_num, q, q_chapter, q_doc_id, q_id, q_text, q_textbook_name, raw_options, self, target_lang)
            normalized.append(item)

        return enforce_normalized_question_totals(normalized, expected_total, is_blueprint, bloom_matrix)
