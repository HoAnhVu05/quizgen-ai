# -*- coding: utf-8 -*-
"""Gemini client pooling, cooldowns, and content/config builders."""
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

_RUN_METRICS_VAR: contextvars.ContextVar[Optional[Dict[str, Any]]] = contextvars.ContextVar("quizgen_generator_run_metrics", default=None)
_GEN_CONFIG_LOCK = threading.Lock()
_GEN_CLIENT_CACHE: Dict[str, Any] = {}
_GEN_MODEL_COOLDOWN_UNTIL: Dict[Tuple[str, str], float] = get_ram_cooldown_map()
_GEN_CONGESTED_MODELS = get_congested_models()
_ROOT_ENV_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.env"))
MAX_KEY_PROBES_PER_MODEL = 5


def key_fingerprint(api_key: str) -> str:
    """Mã định danh ngắn không nhạy cảm của 1 API key dùng cho cooldown khi pool đổi kích thước/thứ tự."""
    k = (api_key or "").strip()
    if not k:
        return "none"
    return hashlib.sha256(k.encode("utf-8")).hexdigest()[:12]

def get_genai_client_for_key(api_key: str) -> Optional[genai.Client]:
    """Lấy hoặc tạo `genai.Client` độc lập cho từng API key (thread-safe, không dùng global state)."""
    k = (api_key or "").strip()
    if not k:
        return None
    with _GEN_CONFIG_LOCK:
        cached = _GEN_CLIENT_CACHE.get(k)
        if cached is not None:
            return cached
        try:
            c = genai.Client(api_key=k)
        except Exception:
            c = None
        if c is not None:
            _GEN_CLIENT_CACHE[k] = c
        return c

def _to_genai_part(part: Any) -> types.Part:
    """Chuyển đổi string / PIL.Image / inline dict / types.Part sang `google.genai.types.Part`."""
    if isinstance(part, types.Part):
        return part
    if isinstance(part, str):
        return types.Part.from_text(text=part)
    if isinstance(part, dict):
        if "mime_type" in part and "data" in part:
            return types.Part.from_bytes(data=part["data"], mime_type=str(part["mime_type"]))
        if "text" in part:
            return types.Part.from_text(text=str(part["text"]))
        return types.Part.model_validate(part)
    if hasattr(part, "save") and hasattr(part, "mode"):
        buf = io.BytesIO()
        img_to_save = part.convert("RGB") if part.mode != "RGB" else part.copy()
        img_to_save.thumbnail((1024, 1024))
        img_to_save.save(buf, format="JPEG", quality=85)
        return types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg")
    return types.Part.from_text(text=str(part))

def _normalize_genai_contents(contents: Any) -> Any:
    """Chuẩn hóa payload `contents` (dict role/parts cũ, list part, hoặc types.Content) cho `google-genai`."""
    if contents is None or isinstance(contents, str):
        return contents
    if isinstance(contents, types.Content):
        return [contents]
    if isinstance(contents, list):
        normalized: List[Any] = []
        for item in contents:
            if isinstance(item, types.Content):
                normalized.append(item)
            elif isinstance(item, dict) and "parts" in item:
                raw_parts = item.get("parts") or []
                parts = [_to_genai_part(p) for p in raw_parts if p is not None]
                normalized.append(types.Content(role=str(item.get("role") or "user"), parts=parts))
            elif isinstance(item, (str, types.Part, dict)) or (hasattr(item, "save") and hasattr(item, "mode")):
                normalized.append(_to_genai_part(item))
            else:
                normalized.append(item)
        return normalized
    return contents

def _build_generate_config(
    system_instruction: Optional[str] = None,
    generation_config: Any = None,
    config: Any = None,
    request_options: Any = None,
    default_timeout_sec: float = 45.0,
) -> types.GenerateContentConfig:
    """Tạo `types.GenerateContentConfig` từ tham số mới hoặc dict `generation_config`/`request_options` cũ."""
    timeout_sec = default_timeout_sec
    if isinstance(request_options, dict) and request_options.get("timeout") is not None:
        try:
            timeout_sec = float(request_options["timeout"])
        except (TypeError, ValueError):
            timeout_sec = default_timeout_sec
    timeout_ms = max(1000, int(round(timeout_sec * 1000)))
    http_opts = types.HttpOptions(timeout=timeout_ms)

    if isinstance(config, types.GenerateContentConfig):
        updates: Dict[str, Any] = {}
        if system_instruction and not config.system_instruction:
            updates["system_instruction"] = system_instruction
        if config.http_options is None:
            updates["http_options"] = http_opts
        return config.model_copy(update=updates) if updates else config

    cfg_kwargs: Dict[str, Any] = {"http_options": http_opts}
    if system_instruction:
        cfg_kwargs["system_instruction"] = system_instruction
    for src in (generation_config, config):
        if isinstance(src, dict):
            for k, v in src.items():
                if v is not None:
                    cfg_kwargs[k] = v
    return types.GenerateContentConfig(**cfg_kwargs)

def parse_gemini_keys_from_env_file(env_path: str = _ROOT_ENV_FILE) -> List[str]:
    """Đọc & khử trùng GEMINI_API_KEYS / GEMINI_API_KEY từ .env."""
    if not env_path or not os.path.exists(env_path):
        return []
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            text = f.read()
    except Exception:
        return []
    raw_list: List[str] = []
    for var_name in ("GEMINI_API_KEYS", "GEMINI_API_KEY"):
        m = re.search(rf"^{var_name}=(.*)$", text, re.MULTILINE)
        if m and m.group(1):
            val = m.group(1).strip().strip('"').strip("'")
            raw_list.extend(x.strip() for x in val.split(",") if x.strip())
    seen = set()
    return [k for k in raw_list if not (k in seen or seen.add(k))]
