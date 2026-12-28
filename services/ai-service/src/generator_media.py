# -*- coding: utf-8 -*-
"""QuestionGenerator JSON parsing, image filter, and Bloom ratio helpers mixin."""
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

class _GeneratorMediaMixin:
    @staticmethod
    def _parse_json_safely(raw_text: str) -> Dict[str, Any]:
        """Giải mã JSON từ LLM an toàn tuyệt đối, xử lý mọi công thức LaTeX (\lambda, \frac, \begin...) và dấu phẩy thừa"""
        if not raw_text:
            return {}
        cleaned = raw_text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

        # 1. Escape trước các lệnh LaTeX (\tan, \frac, \beta, \right, \neq...) để json.loads KHÔNG nuốt thành TAB/FF/BS/CR/LF
        pre_escaped = escape_raw_json_latex(cleaned)
        for candidate in (pre_escaped, cleaned):
            try:
                parsed = json.loads(candidate, strict=False)
                if isinstance(parsed, dict):
                    return repair_question_strings(parsed)
                if isinstance(parsed, list):
                    return repair_question_strings({"questions": parsed})
            except Exception:
                pass

        # 2. Sử dụng thư viện json_repair chuyên dụng phục hồi JSON chứa LaTeX từ LLM
        for candidate in (pre_escaped, cleaned):
            try:
                import json_repair
                repaired_obj = json_repair.loads(candidate)
                if isinstance(repaired_obj, dict):
                    return repair_question_strings(repaired_obj)
                elif isinstance(repaired_obj, list):
                    return repair_question_strings({"questions": repaired_obj})
            except Exception:
                pass

        # 3. Fallback: Escape các ký tự backslash của LaTeX chưa được nhân đôi
        try:
            repaired = escape_raw_json_latex(cleaned)
            obj3 = json.loads(repaired, strict=False)
            if isinstance(obj3, dict):
                return repair_question_strings(obj3)
        except Exception:
            pass

        # 4. Fallback: Trích xuất khối JSON bao bởi { ... }
        try:
            m = re.search(r"(\{.*\})", cleaned, re.DOTALL)
            if m:
                import json_repair
                obj = json_repair.loads(escape_raw_json_latex(m.group(1)))
                if isinstance(obj, dict):
                    return repair_question_strings(obj)
                elif isinstance(obj, list):
                    return repair_question_strings({"questions": obj})
        except Exception:
            pass

        raise ValueError("Không thể giải mã cấu trúc JSON câu hỏi từ phản hồi của mô hình AI.")

    @staticmethod
    def _is_usable_academic_image(img_info: Dict[str, Any]) -> bool:
        """Loại bỏ mã vạch ISBN/EAN, ảnh trang bìa/bản quyền hoặc ảnh lỗi kích thước trước khi đưa vào sinh đề."""
        if not isinstance(img_info, dict):
            return False
        caption = str(img_info.get("caption") or img_info.get("title") or "").lower()
        if any(k in caption for k in ("isbn", "barcode", "mã vạch", "qr code", "printed in", "版权")):
            return False
        if int(img_info.get("repeat_count") or 1) >= 2:
            return False
        meta_w = int(img_info.get("width") or 0)
        meta_h = int(img_info.get("height") or 0)
        if (meta_w > 0 and meta_w < 60) or (meta_h > 0 and meta_h < 60):
            return False
        if meta_w > 0 and meta_h > 0 and max(meta_w / meta_h, meta_h / meta_w) > 6.5:
            return False
        meta_page = img_info.get("page_number") or img_info.get("page")
        if str(meta_page).isdigit() and int(meta_page) == 1 and caption.startswith("hình sơ đồ / minh họa trang 1"):
            return False
        img_ref = str(img_info.get("path") or img_info.get("image_path") or img_info.get("url") or img_info.get("image_url") or "").strip()
        fname = os.path.basename(img_ref.split("?")[0]) if img_ref else ""
        if fname:
            base_d = Path(__file__).resolve().parent.parent.parent / "document-service" / "data"
            cand_paths = [
                Path(img_ref) if os.path.exists(img_ref) else None,
                base_d / "extracted_images" / fname,
                base_d / "question_attachments" / fname,
            ]
            for cp in cand_paths:
                if cp and cp.exists() and cp.is_file():
                    try:
                        with Image.open(cp) as pil_im:
                            rgb = pil_im.convert("RGB")
                            w_p, h_p = rgb.size
                            if w_p < 60 or h_p < 60 or max(w_p / max(h_p, 1), h_p / max(w_p, 1)) > 6.5:
                                return False
                            sample = rgb if max(w_p, h_p) <= 240 else rgb.resize((min(w_p, 240), min(h_p, 240)))
                            sw, sh = sample.size
                            raw = sample.tobytes()
                            total_px = sw * sh
                            c_sum = 0
                            for k in range(0, len(raw), 3):
                                c_sum += abs(raw[k] - raw[k + 1]) + abs(raw[k + 1] - raw[k + 2])
                            c_spread = c_sum / max(1, total_px)
                            y0, y1 = max(0, int(sh * 0.25)), min(sh, int(sh * 0.75))
                            if y1 - y0 >= 6 and sw >= 10:
                                flips = flip_den = vdiff = v_den = ext_cnt = m_cnt = 0
                                prev_r = None
                                for yy in range(y0, y1):
                                    roff = yy * sw * 3
                                    rg = []
                                    pbw = None
                                    for xx in range(sw):
                                        pp = roff + xx * 3
                                        gr = (raw[pp] + raw[pp + 1] + raw[pp + 2]) // 3
                                        rg.append(gr)
                                        if gr < 40 or gr > 215:
                                            ext_cnt += 1
                                        m_cnt += 1
                                        bw = 1 if gr < 140 else 0
                                        if pbw is not None:
                                            if bw != pbw:
                                                flips += 1
                                            flip_den += 1
                                        pbw = bw
                                    if prev_r is not None:
                                        for xx in range(sw):
                                            vdiff += abs(rg[xx] - prev_r[xx])
                                        v_den += sw
                                    prev_r = rg
                                h_flips = flips / max(1, flip_den)
                                v_diff = vdiff / max(1, v_den)
                                ext_frac = ext_cnt / max(1, m_cnt)
                                if c_spread < 12.0 and h_flips > 0.08 and v_diff < 22.0 and ext_frac > 0.70:
                                    return False
                    except Exception:
                        pass
                    break
        return True

    @staticmethod
    def _resolve_section_answer_mode(
        q_type: str,
        explicit_mode: Optional[str],
        exam_standard: Optional[str] = "UNIVERSITY_ABCD",
    ) -> str:
        mode = str(explicit_mode or "").strip().upper()
        std = str(exam_standard or "UNIVERSITY_ABCD").strip().upper()
        if q_type == "ESSAY":
            return "WRITTEN"
        if q_type == "SINGLE_CHOICE":
            return "MCQ_OMR"
        if mode in ("MCQ_OMR", "OMR_2025", "WRITTEN"):
            return mode
        if q_type in ("GROUP_PASSAGE", "MULTIPLE_RESPONSE"):
            return "MCQ_OMR"
        if q_type in ("TRUE_FALSE_GROUP", "SHORT_ANSWER"):
            return "OMR_2025" if std == "THPT_2025" else "WRITTEN"
        return "WRITTEN"

    @staticmethod
    def _extract_bloom_ratios(raw_dist: Optional[Dict[str, Any]]) -> Optional[Dict[str, float]]:
        """Trích xuất bộ trọng số Bloom 4 mức (Nhận biết, Thông hiểu, Vận dụng, Phân tích) từ nhiều định dạng key."""
        if not isinstance(raw_dist, dict) or not raw_dist:
            return None

        def _val(*keys: str) -> float:
            for k in keys:
                if k in raw_dist and raw_dist[k] is not None:
                    try:
                        return max(0.0, float(raw_dist[k]))
                    except (ValueError, TypeError):
                        pass
            return 0.0

        nb = _val("nhanBiet", "nhan_biet", "Nhận biết", "know", "remember")
        th = _val("thongHieu", "thong_hieu", "Thông hiểu", "understand")
        vd = _val("vanDung", "van_dung", "Vận dụng", "apply")
        pt = _val("phanTich", "phan_tich", "Phân tích", "analyze", "evaluate")
        total = nb + th + vd + pt
        if total <= 0:
            return None
        return {
            "nhanBiet": nb / total,
            "thongHieu": th / total,
            "vanDung": vd / total,
            "phanTich": pt / total,
        }

    @staticmethod
    def _allocate_bloom_counts(total_q: int, ratios: Dict[str, float]) -> Dict[str, int]:
        """Phân bổ số câu nguyên dương cho từng mức Bloom theo phương pháp phần dư lớn nhất (sum == total_q)."""
        if total_q <= 0:
            return {"nhanBiet": 0, "thongHieu": 0, "vanDung": 0, "phanTich": 0}
        keys = ["nhanBiet", "thongHieu", "vanDung", "phanTich"]
        raw_vals = {k: ratios.get(k, 0.25) * total_q for k in keys}
        floored = {k: int(raw_vals[k]) for k in keys}
        remainder = total_q - sum(floored.values())
        if remainder > 0:
            by_frac = sorted(keys, key=lambda k: raw_vals[k] - floored[k], reverse=True)
            for k in by_frac[:remainder]:
                floored[k] += 1
        return floored
