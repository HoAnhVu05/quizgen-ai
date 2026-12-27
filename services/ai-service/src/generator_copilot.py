# -*- coding: utf-8 -*-
"""Quanta legacy copilot chat, JSON repair, and RAG context mixin."""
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

from .generator_client import _to_genai_part

class _GeneratorCopilotMixin:
    def _repair_and_parse_json(self, raw_str: str) -> Optional[Dict[str, Any]]:
        """Parse JSON với cơ chế tự động sửa lỗi phổ biến từ LLM (trailing comma, LaTeX backslash chưa escape)."""
        if not raw_str or not raw_str.strip():
            return None
        s = raw_str.strip()
        # Loại bỏ markdown fence thừa nếu có
        if s.startswith("```"):
            s = re.sub(r"^```[a-zA-Z0-9_:-]*\s*", "", s)
            s = re.sub(r"```\s*$", "", s).strip()
        try:
            return json.loads(s)
        except Exception:
            pass

        # Sửa trailing comma trước } hoặc ]
        repaired = re.sub(r",\s*([}\]])", r"\1", s)
        try:
            return json.loads(repaired)
        except Exception:
            pass

        # Escape các dấu backslash đơn lẻ của LaTeX (ví dụ \frac, \alpha, \text)
        # nhưng giữ nguyên \\, \", \/, \b, \f, \n, \r, \t, \uXXXX
        repaired2 = re.sub(r'(?<!\\)\\(?!["\\/bfnrtu])', r'\\\\', repaired)
        try:
            return json.loads(repaired2)
        except Exception:
            return None

    def _extract_and_validate_actions(self, reply_text: str) -> tuple[str, List[Dict[str, Any]]]:
        """Trích xuất, sửa lỗi JSON, chuẩn hóa schema các Action Cards và làm sạch Markdown trả về."""
        if not reply_text:
            return "", []

        action_pattern = re.compile(
            r"```action:(support_ticket|exam_blueprint|navigate|patch_question|import_exam|export_docx)\s*([\s\S]*?)(?:```|$)"
        )
        actions: List[Dict[str, Any]] = []
        clean_text = reply_text

        for match in action_pattern.finditer(reply_text):
            action_type = match.group(1)
            raw_json = match.group(2).strip()
            parsed = self._repair_and_parse_json(raw_json)
            if isinstance(parsed, dict):
                # Chuẩn hóa tối thiểu theo từng loại action
                if action_type == "support_ticket":
                    parsed.setdefault("title", "Yêu cầu hỗ trợ kỹ thuật & đối soát")
                    parsed.setdefault("category", "system_bug")
                    parsed.setdefault("description", "Người dùng cần hỗ trợ từ Quanta Copilot.")
                elif action_type == "exam_blueprint":
                    parsed["questionCount"] = int(parsed.get("questionCount") or 20)
                elif action_type == "navigate":
                    parsed.setdefault("targetScreen", "dashboard")
                    parsed.setdefault("label", "Chuyển màn hình")
                actions.append({"type": action_type, "data": parsed})
                clean_text = clean_text.replace(match.group(0), "")

        return clean_text.strip(), actions

    async def _fetch_rag_context(
        self,
        message: str,
        doc_id: Optional[str],
        all_docs: List[Dict[str, Any]],
        system_docs: List[Dict[str, Any]],
    ) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Truy vấn bất đồng bộ rag-service (port 8003) với top_k mở rộng, MMR và tìm kiếm thông minh."""
        clean_msg = (message or "").strip().lower()
        academic_keywords = [
            "trang", "định nghĩa", "khái niệm", "nói gì", "ở đâu", "giải thích",
            "thuật toán", "công thức", "chương", "sách", "phân tích", "nội dung",
            "tóm tắt", "bài", "phần", "mục", "ví dụ", "đề", "câu hỏi", "hình",
            "đồ thị", "sơ đồ", "so sánh", "ưu điểm", "nhược điểm", "nguyên lý",
            "quy trình", "tính", "chứng minh", "giáo trình", "tài liệu", "ôn tập"
        ]
        support_only = any(kw in clean_msg for kw in ["thanh toán", "nạp tiền", "zalo", "hotline", "support"]) and not any(
            kw in clean_msg for kw in ["giáo trình", "chương", "công thức", "thuật toán", "định nghĩa"]
        )
        has_academic_kw = any(kw in clean_msg for kw in academic_keywords)
        is_casual_chat = (
            not has_academic_kw
            and len(clean_msg) <= 45
        )
        is_academic_query = (
            has_academic_kw
            or (bool(doc_id) and not is_casual_chat and not support_only)
            or (len(clean_msg) > 45 and not support_only)
        )
        if not is_academic_query:
            return [], []

        is_broad_query = any(kw in clean_msg for kw in ["tóm tắt", "chương", "tổng hợp", "toàn bộ", "ôn tập", "mục lục", "khái quát"])
        top_k = 12 if is_broad_query else 8

        # Khớp thông minh tên sách được nhắc tới trong câu hỏi nếu chưa chọn doc_id
        target_doc = doc_id
        if not target_doc:
            combined_docs = (all_docs or []) + (system_docs or [])
            for d in combined_docs:
                d_name = str(d.get("name") or "").strip().lower()
                if d_name and len(d_name) > 4:
                    short_name = re.sub(r"\.(pdf|docx?|txt)$", "", d_name).strip()
                    if short_name in clean_msg or d_name in clean_msg:
                        target_doc = d.get("id")
                        break

        rag_url = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/") + "/query-context"
        rag_payload: Dict[str, Any] = {
            "query": message,
            "top_k": top_k,
            "use_mmr": True,
            "expand_context": True,
        }
        if target_doc:
            rag_payload["document_id"] = target_doc

        rag_chunks: List[Dict[str, Any]] = []
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(rag_url, json=rag_payload)
                if resp.status_code == 200:
                    rag_data = resp.json()
                    rag_chunks = rag_data.get("citationCards") or rag_data.get("chunks") or []
        except Exception as e:
            print(f"[AI-COPILOT] RAG async lookup warning: {e}")

        rag_sources: List[Dict[str, Any]] = []
        seen_src = set()
        for rc in rag_chunks[:8]:
            d_name = rc.get("documentName") or rc.get("document_name") or "Giáo trình"
            p_num = rc.get("pageNumber") or rc.get("page_number") or 1
            chap = rc.get("chapter") or ""
            key = (d_name, p_num)
            if key not in seen_src:
                seen_src.add(key)
                rag_sources.append({"documentName": d_name, "pageNumber": p_num, "chapter": chap})

        return rag_chunks, rag_sources

    def _build_gemini_contents(
        self,
        message: str,
        history: Optional[List[Dict[str, Any]]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
    ) -> List[types.Content]:
        """Xây dựng payload multi-turn (`types.Content`) cho Gemini hỗ trợ ảnh, PDF và tệp văn bản đính kèm."""
        contents: List[types.Content] = []
        if history:
            for h in history[-10:]:
                role_tag = "user" if h.get("role") == "user" else "model"
                h_content = str(h.get("content") or "").strip()
                if h_content:
                    contents.append(types.Content(role=role_tag, parts=[types.Part.from_text(text=h_content)]))

        user_parts: List[types.Part] = []
        text_prompt = message or ""

        if attachments:
            for att_idx, att in enumerate(attachments[:5]):
                name = str(att.get("name") or "file")
                mime = str(att.get("mimeType") or att.get("type") or "").lower()
                text_content = att.get("textContent")
                raw_data = att.get("data") or ""
                att_url = str(att.get("url") or att.get("fileUrl") or "").strip()

                if text_content:
                    text_prompt += f"\n\n[Nội dung tệp đính kèm '{name}'" + (f" | url={att_url}]" if att_url else "]") + f":\n{str(text_content)[:15000]}"
                elif raw_data:
                    b64_part = raw_data.split(",", 1)[1] if "," in raw_data else raw_data
                    try:
                        decoded_bytes = base64.b64decode(b64_part)
                        if mime.startswith("image/"):
                            try:
                                img = Image.open(io.BytesIO(decoded_bytes))
                                if max(img.size) > 2048:
                                    img.thumbnail((2048, 2048))
                                user_parts.append(_to_genai_part(img))
                            except Exception:
                                user_parts.append(types.Part.from_bytes(data=decoded_bytes, mime_type=mime))
                            text_prompt += f"\n[Ảnh đính kèm #{att_idx}: '{name}'" + (f" | url={att_url}]" if att_url else "]")
                        elif mime == "application/pdf":
                            user_parts.append(types.Part.from_bytes(data=decoded_bytes, mime_type="application/pdf"))
                            text_prompt += f"\n[Tệp PDF đính kèm #{att_idx}: '{name}'" + (f" | url={att_url}]" if att_url else "]")
                        elif mime.startswith("text/") or name.lower().endswith((".txt", ".csv", ".md")):
                            txt_preview = decoded_bytes.decode("utf-8", errors="ignore")[:12000]
                            text_prompt += f"\n\n[Nội dung tệp '{name}'" + (f" | url={att_url}]" if att_url else "]") + f":\n{txt_preview}"
                        else:
                            text_prompt += f"\n[Người dùng đã đính kèm tệp '{name}' ({mime or 'file'})" + (f" | url={att_url}]" if att_url else "]")
                    except Exception as att_err:
                        print(f"[AI-COPILOT] Lỗi giải mã tệp đính kèm {name}: {att_err}")
                        text_prompt += f"\n[Người dùng đã đính kèm tệp: {name} ({mime})" + (f" | url={att_url}]" if att_url else "]")
                elif att_url:
                    text_prompt += f"\n[Tệp đính kèm sẵn #{att_idx}: '{name}' ({mime or 'file'}) | url={att_url}]"

        user_parts.insert(0, types.Part.from_text(text=text_prompt.strip() or "Hãy phân tích tệp đính kèm giúp tôi."))
        contents.append(types.Content(role="user", parts=user_parts))
        return contents

    async def chat_with_copilot(
        self,
        message: str,
        history: Optional[List[Dict[str, str]]] = None,
        context: Optional[Dict[str, Any]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        academic_memory: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Trò chuyện thông minh với QuizGen Copilot qua Agentic ReAct Native Function Calling."""
        try:
            from .copilot_agent import run_copilot_agent
        except ImportError:
            from src.copilot_agent import run_copilot_agent
        return await run_copilot_agent(
            generator=self,
            message=message,
            history=history,
            context=context,
            attachments=attachments,
            academic_memory=academic_memory,
        )

    async def chat_with_copilot_stream(
        self,
        message: str,
        history: Optional[List[Dict[str, str]]] = None,
        context: Optional[Dict[str, Any]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        academic_memory: Optional[Dict[str, Any]] = None,
    ):
        """Async generator phát sự kiện SSE streaming (status -> chunk -> done) từ Agentic ReAct Loop."""
        try:
            from .copilot_agent import run_copilot_agent_stream
        except ImportError:
            from src.copilot_agent import run_copilot_agent_stream
        async for ev in run_copilot_agent_stream(
            generator=self,
            message=message,
            history=history,
            context=context,
            attachments=attachments,
            academic_memory=academic_memory,
        ):
            yield ev
