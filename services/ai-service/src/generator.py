# -*- coding: utf-8 -*-
"""
QUIZGEN AI - QUESTION GENERATOR
Mô-đun sinh câu hỏi trắc nghiệm Đa phương thức (Multimodal Question Generator):
- Tích hợp Gemini 2.5 Flash Vision hỗ trợ đồng thời Văn bản học liệu & Hình vẽ/Đồ thị/Sơ đồ
- Chuẩn hóa đầu ra công thức khoa học dạng LaTeX ($...$)
- Gán cờ `has_image`, `image_url`, `image_caption` và `has_formula`
"""

import json
import os
import sqlite3
import sys
import time
import base64
import io
import re
import asyncio
import contextvars
import hashlib
import threading

from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

_RUN_METRICS_VAR: contextvars.ContextVar[Optional[Dict[str, Any]]] = contextvars.ContextVar(
    "quizgen_generator_run_metrics", default=None
)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Configure trusted SSL certificates on Windows for gRPC and Google GenAI
try:
    import certifi
    ca_path = certifi.where()
    if os.path.exists(ca_path):
        os.environ["SSL_CERT_FILE"] = ca_path
        os.environ["REQUESTS_CA_BUNDLE"] = ca_path
        os.environ["GRPC_DEFAULT_SSL_ROOTS_FILE_PATH"] = ca_path
except Exception:
    pass

from PIL import Image
from google import genai
from google.genai import types
try:
    from dotenv import load_dotenv
    load_dotenv()
    root_env = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.env"))
    if os.path.exists(root_env):
        load_dotenv(root_env)
except Exception:
    pass

try:
    from .prompts import BLOOM_SYSTEM_PROMPT, get_domain_system_prompt, detect_textbook_language
    from .quality_guard import (
        build_batch_context_slices,
        escape_raw_json_latex,
        format_chunks_context,
        repair_latex_control_chars,
        repair_question_strings,
        run_ai_critic_pass,
    )
except ImportError:
    from src.prompts import BLOOM_SYSTEM_PROMPT, get_domain_system_prompt, detect_textbook_language
    from src.quality_guard import (
        build_batch_context_slices,
        escape_raw_json_latex,
        format_chunks_context,
        repair_latex_control_chars,
        repair_question_strings,
        run_ai_critic_pass,
    )


try:
    from .quanta_v3.shared_runtime_store import (
        get_congested_models,
        get_generator_fallback_models,
        get_generator_model_map,
        get_model_timeouts,
        get_ram_cooldown_map,
        is_model_in_cooldown,
        record_gemini_error_cooldown,
    )
except ImportError:
    try:
        from src.quanta_v3.shared_runtime_store import (
            get_congested_models,
            get_generator_fallback_models,
            get_generator_model_map,
            get_model_timeouts,
            get_ram_cooldown_map,
            is_model_in_cooldown,
            record_gemini_error_cooldown,
        )
    except ImportError:
        from quanta_v3.shared_runtime_store import (
            get_congested_models,
            get_generator_fallback_models,
            get_generator_model_map,
            get_model_timeouts,
            get_ram_cooldown_map,
            is_model_in_cooldown,
            record_gemini_error_cooldown,
        )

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
        img_to_save = part if part.mode in ("RGB", "RGBA", "L", "LA") else part.convert("RGB")
        img_to_save.save(buf, format="PNG")
        return types.Part.from_bytes(data=buf.getvalue(), mime_type="image/png")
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


class QuestionGenerator:
    def __init__(self):
        self._env_path = _ROOT_ENV_FILE
        self._keys_lock = threading.Lock()
        self._rr_cursor = 0
        self._last_env_check = time.monotonic()
        self._last_env_mtime = os.path.getmtime(self._env_path) if os.path.exists(self._env_path) else 0.0

        # Hỗ trợ Multi-Key Pool (GEMINI_API_KEYS=key1,key2... hoặc GEMINI_API_KEY), ưu tiên file .env mới nhất nếu có
        file_keys = parse_gemini_keys_from_env_file(self._env_path)
        env_raw = ",".join(
            part for part in (os.getenv("GEMINI_API_KEYS", ""), os.getenv("GEMINI_API_KEY", "")) if part
        )
        env_keys = [k.strip() for k in env_raw.split(",") if k.strip()]
        seen_init = set()
        merged_keys = [k for k in [*file_keys, *env_keys] if not (k in seen_init or seen_init.add(k))]

        self.api_keys = merged_keys
        self._loaded_keys_snapshot = list(self.api_keys)
        self.current_key_idx = 0
        self.api_key = self.api_keys[0] if self.api_keys else ""
        self.model = None
        self.model_name = os.getenv("AI_MODEL", "gemini-3-flash-preview").strip() or "gemini-3-flash-preview"
        self.last_critic_audit: Dict[str, Any] = {}
        self._init_model()

    def begin_run_metrics(self) -> Tuple[Dict[str, Any], contextvars.Token]:
        """Khởi tạo bộ đếm token & critic audit cô lập theo từng request/coroutine (chống race condition)."""
        bucket: Dict[str, Any] = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "critic_audit": {},
            "lock": threading.Lock(),
        }
        tok = _RUN_METRICS_VAR.set(bucket)
        return bucket, tok

    def end_run_metrics(self, token: contextvars.Token) -> None:
        try:
            _RUN_METRICS_VAR.reset(token)
        except Exception:
            pass

    def _add_run_tokens(self, prompt_tok: int, completion_tok: int) -> None:
        p = int(prompt_tok or 0)
        c = int(completion_tok or 0)
        bucket = _RUN_METRICS_VAR.get()
        if bucket is not None:
            with bucket["lock"]:
                bucket["prompt_tokens"] += p
                bucket["completion_tokens"] += c
        else:
            self.last_prompt_tokens = int(getattr(self, "last_prompt_tokens", 0) or 0) + p
            self.last_completion_tokens = int(getattr(self, "last_completion_tokens", 0) or 0) + c

    def _set_run_critic_audit(self, audit: Dict[str, Any]) -> None:
        bucket = _RUN_METRICS_VAR.get()
        if bucket is not None:
            with bucket["lock"]:
                bucket["critic_audit"] = dict(audit or {})
        else:
            self.last_critic_audit = audit

    def refresh_keys_if_changed(self, force: bool = False) -> List[str]:
        """Tự động nạp nóng .env khi có key mới thêm/bớt mà không cần khởi động lại service."""
        now_m = time.monotonic()
        with self._keys_lock:
            if self.api_keys != self._loaded_keys_snapshot:
                return list(self.api_keys)
            if not force and (now_m - self._last_env_check) < 2.0:
                return list(self.api_keys)
            self._last_env_check = now_m
            if not self._env_path or not os.path.exists(self._env_path):
                return list(self.api_keys)
            try:
                mtime = os.path.getmtime(self._env_path)
            except OSError:
                return list(self.api_keys)
            if not force and mtime == self._last_env_mtime:
                return list(self.api_keys)
            self._last_env_mtime = mtime
            reloaded = parse_gemini_keys_from_env_file(self._env_path)
            if reloaded and reloaded != self.api_keys:
                self.api_keys = reloaded
                self._loaded_keys_snapshot = list(reloaded)
                self.current_key_idx = self.current_key_idx % len(self.api_keys)
                self.api_key = self.api_keys[self.current_key_idx]
                os.environ["GEMINI_API_KEYS"] = ",".join(self.api_keys)
                print(f"[AI-SERVICE] Đã tự động nạp nóng Pool API Key mới ({len(self.api_keys)} keys).")
            return list(self.api_keys)

    def acquire_key_ring(self) -> Tuple[List[str], int]:
        """Chia tải Round-Robin cho từng request: mỗi request bắt đầu từ một key khác nhau để chạy song song toàn bộ pool."""
        keys = self.refresh_keys_if_changed()
        with self._keys_lock:
            if not keys:
                return ([""], 0)
            start_idx = self._rr_cursor % len(keys)
            self._rr_cursor = (self._rr_cursor + 1) % max(1, len(keys) * 1000)
            return (keys, start_idx)

    def _get_active_key(self) -> str:
        if not self.api_keys:
            return ""
        return self.api_keys[self.current_key_idx % len(self.api_keys)]

    def _rotate_key(self) -> str:
        if len(self.api_keys) > 1:
            self.current_key_idx = (self.current_key_idx + 1) % len(self.api_keys)
            self.api_key = self.api_keys[self.current_key_idx]
            try:
                get_genai_client_for_key(self.api_key)
                print(f"[AI-SERVICE] Đã xoay sang API Key dự phòng #{self.current_key_idx + 1}/{len(self.api_keys)}")
            except Exception as e:
                print(f"[AI-SERVICE] Lỗi cấu hình API Key dự phòng: {e}")
        return self.api_key

    def _init_model(self):
        active_key = self._get_active_key()
        if active_key:
            # Ưu tiên các model khả dụng nhanh nhất trước để tránh 404 retry gây trễ
            preferred_candidates = [self.model_name, *get_generator_fallback_models()]
            seen_pref = set()
            preferred_candidates = [c for c in preferred_candidates if c and not (c in seen_pref or seen_pref.add(c))]
            for candidate in preferred_candidates:
                try:
                    client = get_genai_client_for_key(active_key)
                    if client is None:
                        client = genai.Client(api_key=active_key)
                    self.model = client
                    self.model_name = candidate
                    print(f"[AI-SERVICE] Model {candidate} kết nối thành công với API Key (Pool size: {len(self.api_keys)}).")
                    break
                except Exception as e:
                    print(f"[AI-SERVICE] Model {candidate} test failed: {e}")
                    self.model = None

    def _get_configured_default_model(self) -> Optional[str]:
        try:
            try:
                from .quanta_v3.executors.common import fetch_system_master_config_sync
            except ImportError:
                try:
                    from src.quanta_v3.executors.common import fetch_system_master_config_sync
                except ImportError:
                    from quanta_v3.executors.common import fetch_system_master_config_sync
            cfg = fetch_system_master_config_sync(timeout=0.5)
            m = cfg.get("default_ai_model") if isinstance(cfg, dict) else None
            if isinstance(m, str) and m.strip():
                return m.strip()
        except Exception:
            pass
        return None

    def _resolve_candidate_models(self) -> List[str]:
        configured = self._get_configured_default_model() or self.model_name
        model_map = get_generator_model_map()
        prioritized = model_map.get(configured, [configured])
        candidates = [*prioritized, self.model_name, *get_generator_fallback_models()]
        seen = set()
        return [c for c in candidates if c and not (c in seen or seen.add(c))]

    def _record_gen_error(self, cand: str, key_fp: str, e: Exception) -> str:
        """Ghi nhận cooldown qua shared_runtime_store; trả về 'rotate' | 'skip_model' | 'raise'."""
        err_kind = record_gemini_error_cooldown(cand, key_fp, e)
        if err_kind in ("rate_limit", "not_found"):
            return "rotate"
        if err_kind == "server_error":
            return "skip_model"
        return "raise"

    def _build_bound_model(self, cand: str, active_key: str, system_instruction: Optional[str] = None) -> genai.Client:
        key_client = get_genai_client_for_key(active_key) if active_key else None
        if key_client is not None:
            return key_client
        return genai.Client(api_key=active_key) if active_key else genai.Client()

    def _generate_with_fallback(self, system_instruction: Optional[str] = None, **kwargs):
        """Phân bổ Round-Robin song song theo từng key (gắn client độc lập) và fallback model khi gặp 429/404/503/timeout."""
        unique_candidates = self._resolve_candidate_models()
        keys, start_idx = self.acquire_key_ring()
        congested_models = get_congested_models()
        timeouts = get_model_timeouts()
        last_err = None
        overall_deadline = time.monotonic() + float(timeouts.get("generator_overall_deadline", 65.0))
        max_probes = min(len(keys), MAX_KEY_PROBES_PER_MODEL)
        call_kwargs = dict(kwargs)
        raw_contents = call_kwargs.pop("contents", None)
        norm_contents = _normalize_genai_contents(raw_contents)
        generation_config = call_kwargs.pop("generation_config", None)
        explicit_config = call_kwargs.pop("config", None)
        explicit_req_opts = call_kwargs.pop("request_options", None)

        for cand in unique_candidates:
            if is_model_in_cooldown(cand, "*"):
                continue
            if time.monotonic() >= overall_deadline:
                break
            default_t = (
                float(timeouts.get("generator_congested", 15.0))
                if cand in congested_models
                else float(timeouts.get("generator_default", 45.0))
            )
            gen_cfg = _build_generate_config(
                system_instruction=system_instruction,
                generation_config=generation_config,
                config=explicit_config,
                request_options=explicit_req_opts,
                default_timeout_sec=default_t,
            )
            probes_made = 0
            for offset in range(len(keys)):
                if is_model_in_cooldown(cand, "*") or time.monotonic() >= overall_deadline:
                    break
                if probes_made >= max_probes:
                    break
                active_key = keys[(start_idx + offset) % len(keys)]
                fp = key_fingerprint(active_key)
                if is_model_in_cooldown(cand, fp):
                    continue
                probes_made += 1
                try:
                    client = self._build_bound_model(cand, active_key, system_instruction=system_instruction)
                    res = client.models.generate_content(
                        model=cand,
                        contents=norm_contents,
                        config=gen_cfg,
                    )
                    if not system_instruction:
                        self.model = client
                    if "lite" not in cand.lower() and cand not in congested_models and cand != "gemini-3-flash-preview":
                        self.model_name = cand
                    usage = getattr(res, "usage_metadata", None)
                    if usage is not None:
                        self._add_run_tokens(getattr(usage, "prompt_token_count", 0), getattr(usage, "candidates_token_count", 0))
                    return res
                except Exception as e:
                    last_err = e
                    action = self._record_gen_error(cand, fp, e)
                    if action == "rotate":
                        continue
                    if action == "skip_model":
                        break
                    raise e
        if last_err:
            raise last_err
        raise RuntimeError("RATE_LIMIT_COOLDOWN: Các mô hình Gemini hiện tạm hết hạn mức hoặc quá tải.")

    def _generate_stream_with_fallback(self, system_instruction: Optional[str] = None, **kwargs):
        """Phiên bản streaming song song của _generate_with_fallback: tự động Round-Robin Key Pool & Model dự phòng."""
        unique_candidates = self._resolve_candidate_models()
        keys, start_idx = self.acquire_key_ring()
        congested_models = get_congested_models()
        timeouts = get_model_timeouts()
        last_err = None
        overall_deadline = time.monotonic() + float(timeouts.get("generator_overall_deadline", 65.0))
        max_probes = min(len(keys), MAX_KEY_PROBES_PER_MODEL)
        call_kwargs = dict(kwargs)
        raw_contents = call_kwargs.pop("contents", None)
        norm_contents = _normalize_genai_contents(raw_contents)
        generation_config = call_kwargs.pop("generation_config", None)
        explicit_config = call_kwargs.pop("config", None)
        explicit_req_opts = call_kwargs.pop("request_options", None)

        for cand in unique_candidates:
            if is_model_in_cooldown(cand, "*"):
                continue
            if time.monotonic() >= overall_deadline:
                break
            default_t = (
                float(timeouts.get("generator_congested", 15.0))
                if cand in congested_models
                else float(timeouts.get("generator_default", 45.0))
            )
            gen_cfg = _build_generate_config(
                system_instruction=system_instruction,
                generation_config=generation_config,
                config=explicit_config,
                request_options=explicit_req_opts,
                default_timeout_sec=default_t,
            )
            probes_made = 0
            for offset in range(len(keys)):
                if is_model_in_cooldown(cand, "*") or time.monotonic() >= overall_deadline:
                    break
                if probes_made >= max_probes:
                    break
                active_key = keys[(start_idx + offset) % len(keys)]
                fp = key_fingerprint(active_key)
                if is_model_in_cooldown(cand, fp):
                    continue
                probes_made += 1
                yielded_any = False
                try:
                    client = self._build_bound_model(cand, active_key, system_instruction=system_instruction)
                    res_stream = client.models.generate_content_stream(
                        model=cand,
                        contents=norm_contents,
                        config=gen_cfg,
                    )
                    if not system_instruction:
                        self.model = client
                    if "lite" not in cand.lower() and cand not in congested_models and cand != "gemini-3-flash-preview":
                        self.model_name = cand
                    last_usage = None
                    for chunk in res_stream:
                        u = getattr(chunk, "usage_metadata", None)
                        if u is not None:
                            last_usage = u
                        yielded_any = True
                        yield chunk
                    if last_usage is not None:
                        self._add_run_tokens(getattr(last_usage, "prompt_token_count", 0), getattr(last_usage, "candidates_token_count", 0))
                    return
                except Exception as e:
                    if yielded_any:
                        raise e
                    last_err = e
                    action = self._record_gen_error(cand, fp, e)
                    if action == "rotate":
                        continue
                    if action == "skip_model":
                        break
                    raise e
        if last_err:
            raise last_err
        raise RuntimeError("RATE_LIMIT_COOLDOWN: Các mô hình Gemini hiện tạm hết hạn mức hoặc quá tải.")

    def _prepare_image_part(self, img_data: Any) -> Optional[Image.Image]:
        """Chuyển đổi dữ liệu ảnh (file path, bytes, base64 hoặc PIL.Image) thành đối tượng PIL.Image"""
        if isinstance(img_data, Image.Image):
            return img_data
        if isinstance(img_data, str):
            # 1. Kiểm tra nếu là file path trực tiếp trên ổ đĩa
            if os.path.exists(img_data) and os.path.isfile(img_data):
                try:
                    return Image.open(img_data)
                except Exception as err:
                    print(f"[AI-SERVICE] Không thể mở ảnh từ đường dẫn {img_data}: {err}")
            
            # 2. Tìm kiếm trong các thư mục media của document-service hoặc tải qua HTTP trong Docker
            clean_name = os.path.basename(img_data.split("?")[0])
            base_dir = Path(__file__).resolve().parent.parent.parent / "document-service" / "data"
            candidate_paths = [
                base_dir / "extracted_images" / clean_name,
                base_dir / "question_attachments" / clean_name,
                base_dir / "forum_attachments" / clean_name,
                base_dir / "uploads" / clean_name,
            ]
            for cp in candidate_paths:
                if cp.exists() and cp.is_file():
                    try:
                        return Image.open(str(cp))
                    except Exception:
                        pass

            if clean_name and (img_data.startswith("/") or img_data.startswith("http")):
                try:
                    import urllib.request
                    doc_svc = os.getenv("DOCUMENT_SERVICE_URL", "http://document-service:8002" if os.path.exists("/.dockerenv") else "http://127.0.0.1:8002").rstrip("/")
                    target_u = img_data if img_data.startswith("http") else f"{doc_svc}/images/{clean_name}"
                    req_im = urllib.request.Request(target_u, headers={"User-Agent": "QuizGenAI-Generator/1.0"})
                    with urllib.request.urlopen(req_im, timeout=4) as resp_im:
                        return Image.open(io.BytesIO(resp_im.read()))
                except Exception:
                    pass

            # 3. Kiểm tra nếu là base64 data URI
            if "base64," in img_data:
                img_data = img_data.split("base64,")[1]
            try:
                raw_bytes = base64.b64decode(img_data)
                return Image.open(io.BytesIO(raw_bytes))
            except Exception:
                pass
        elif isinstance(img_data, bytes):
            try:
                return Image.open(io.BytesIO(img_data))
            except Exception:
                pass
        return None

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

    def _generate_blueprint_fallback_section(
        self,
        q_type: str,
        count: int,
        sec_id: str,
        sec_title: str,
        sec_passage: Optional[Dict[str, Any]],
        chunks: List[Dict[str, Any]],
        textbook_name: str,
        chapter_name: str,
        cloze_mode: bool = False,
        answer_mode: Optional[str] = None,
        exam_standard: Optional[str] = "UNIVERSITY_ABCD",
    ) -> List[Dict[str, Any]]:
        eff_mode = self._resolve_section_answer_mode(q_type, answer_mode, exam_standard)
        results = []
        snippets = []
        for c in chunks:
            txt = (c.get("text") or c.get("text_snippet") or "").strip()
            for s in txt.split("\n"):
                s = s.strip()
                if len(s) > 30 and not s.startswith("#") and not re.search(r"\.{4,}", s):
                    snippets.append(s)
        if not snippets:
            snippets = [
                f"Kiến thức cốt lõi và phương pháp ứng dụng trong học phần {textbook_name}.",
                f"Nguyên lý vận hành và mô hình đánh giá theo chuẩn chương trình đào tạo.",
                f"Đặc tính kỹ thuật và giải pháp tối ưu hóa các thông số bài toán.",
                f"Quy trình thực nghiệm và kiểm soát sai số trong khảo sát học thuật."
            ]

        if q_type == "TRUE_FALSE_GROUP":
            for i in range(count):
                base_s = snippets[(i * 4) % len(snippets)]
                s1 = snippets[(i * 4 + 1) % len(snippets)]
                s2 = snippets[(i * 4 + 2) % len(snippets)]
                s3 = snippets[(i * 4 + 3) % len(snippets)]
                tf_item: Dict[str, Any] = {
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": f"Xét các nhận định chuyên môn liên quan đến nội dung '{chapter_name}': {base_s[:100]}...",
                    "questionType": "TRUE_FALSE_GROUP",
                    "answerMode": eff_mode,
                    "bloomLevel": "Thông hiểu",
                    "statements": [
                        {"id": f"stmt-a-{i}", "label": "a", "text": f"Nhận định 1: {base_s[:120]}.", "isCorrect": True, "explanation": "Phù hợp với nội dung chuẩn của tài liệu."},
                        {"id": f"stmt-b-{i}", "label": "b", "text": f"Nhận định 2: {s1[:100]} là hoàn toàn không thể xảy ra.", "isCorrect": False, "explanation": "Khẳng định này sai lệch so với nguyên lý thực nghiệm."},
                        {"id": f"stmt-c-{i}", "label": "c", "text": f"Nhận định 3: {s2[:120]}.", "isCorrect": True, "explanation": "Nội dung này được định nghĩa chuẩn xác trong giáo trình."},
                        {"id": f"stmt-d-{i}", "label": "d", "text": f"Nhận định 4: Không có mối tương quan giữa các biến số trong {s3[:100]}.", "isCorrect": False, "explanation": "Nhận định mâu thuẫn với quy luật tương quan."}
                    ],
                    "explanation": f"Tổng hợp đối soát 4 nhận định học thuật về {chapter_name}.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                }
                if eff_mode == "MCQ_OMR":
                    tf_item["options"] = [
                        {"id": "opt-a", "label": "A", "text": "a-Đ, b-S, c-Đ, d-S"},
                        {"id": "opt-b", "label": "B", "text": "a-Đ, b-Đ, c-S, d-S"},
                        {"id": "opt-c", "label": "C", "text": "a-S, b-Đ, c-Đ, d-S"},
                        {"id": "opt-d", "label": "D", "text": "a-S, b-S, c-Đ, d-Đ"},
                    ]
                    tf_item["correctAnswerId"] = "opt-a"
                results.append(tf_item)
        elif q_type == "GROUP_PASSAGE":
            if cloze_mode:
                blanks_str = ", ".join([f"({idx+1}) ______" for idx in range(count)])
                p_content = (
                    sec_passage.get("content")
                    if sec_passage and sec_passage.get("content")
                    else f"Trong học phần {textbook_name} ({chapter_name}), nội dung trọng tâm bao gồm {blanks_str} để đảm bảo độ chính xác khoa học và tính nhất quán thực tiễn."
                )
                p_title = (
                    sec_passage.get("title")
                    if sec_passage and sec_passage.get("title")
                    else f"Đoạn văn đục lỗ (Cloze Test) — {textbook_name}"
                )
                p_data = {"id": f"pass-{sec_id}", "title": p_title, "content": p_content, "isCloze": True}
            else:
                p_content = sec_passage.get("content") if sec_passage and sec_passage.get("content") else (" ".join(snippets[:4])[:400] or "Nội dung bài đọc học thuật phân tích chuyên sâu.")
                p_title = sec_passage.get("title") if sec_passage and sec_passage.get("title") else f"Ngữ cảnh tình huống môn {textbook_name}"
                p_data = {"id": f"pass-{sec_id}", "title": p_title, "content": p_content, "isCloze": False}
            for i in range(count):
                focus_s = snippets[(i + 1) % len(snippets)]
                if eff_mode == "WRITTEN":
                    q_stem = (
                        f"Điền từ/cụm từ phù hợp vào chỗ trống ({i+1}) trong đoạn văn trên:"
                        if cloze_mode
                        else f"Dựa vào bài đọc trên, hãy trả lời ngắn gọn về nội dung '{focus_s[:60]}...':"
                    )
                    results.append({
                        "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                        "question": q_stem,
                        "questionType": "GROUP_PASSAGE",
                        "answerMode": "WRITTEN",
                        "passageData": p_data,
                        "bloomLevel": "Vận dụng",
                        "options": [],
                        "shortAnswer": f"Đáp án điền chỗ trống ({i+1})",
                        "sampleAnswer": f"Căn cứ nội dung '{focus_s[:80]}' trong đoạn văn.",
                        "explanation": f"Căn cứ trực tiếp vào đoạn văn bản học liệu của phần {sec_title}.",
                        "sectionId": sec_id,
                        "sectionTitle": sec_title
                    })
                else:
                    q_stem = (
                        f"Chọn phương án đúng nhất điền vào chỗ trống ({i+1}) trong đoạn văn trên:"
                        if cloze_mode
                        else f"Dựa vào đoạn văn bản trên, kết luận nào sau đây giải thích đúng nhất về '{focus_s[:60]}...'?"
                    )
                    results.append({
                        "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                        "question": q_stem,
                        "questionType": "GROUP_PASSAGE",
                        "answerMode": "MCQ_OMR",
                        "passageData": p_data,
                        "bloomLevel": "Vận dụng",
                        "options": [
                            {"id": "opt-a", "label": "A", "text": f"Phù hợp với cơ chế: {focus_s[:80]}."},
                            {"id": "opt-b", "label": "B", "text": "Mâu thuẫn với nội dung được trình bày trong bài đọc."},
                            {"id": "opt-c", "label": "C", "text": "Chỉ xảy ra khi loại trừ toàn bộ các yếu tố môi trường."},
                            {"id": "opt-d", "label": "D", "text": "Không xác định được theo dữ liệu bài viết."}
                        ],
                        "correctAnswerId": "opt-a",
                        "explanation": f"Căn cứ trực tiếp vào đoạn văn bản học liệu của phần {sec_title}.",
                        "sectionId": sec_id,
                        "sectionTitle": sec_title
                    })
        elif q_type == "MATCHING":
            for i in range(count):
                s1 = snippets[(i * 4) % len(snippets)]
                s2 = snippets[(i * 4 + 1) % len(snippets)]
                s3 = snippets[(i * 4 + 2) % len(snippets)]
                s4 = snippets[(i * 4 + 3) % len(snippets)]
                m_item: Dict[str, Any] = {
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": f"Ghép mỗi khái niệm/thuật ngữ ở Cột A với nội dung tương ứng ở Cột B ({chapter_name}):",
                    "questionType": "MATCHING",
                    "answerMode": eff_mode,
                    "bloomLevel": "Thông hiểu",
                    "matchingPairs": [
                        {"id": f"pair-1-{i}", "leftText": f"Nội dung A1: {s1[:45]}", "rightText": f"Giải thích tương ứng ({textbook_name}) 1"},
                        {"id": f"pair-2-{i}", "leftText": f"Nội dung A2: {s2[:45]}", "rightText": f"Giải thích tương ứng ({textbook_name}) 2"},
                        {"id": f"pair-3-{i}", "leftText": f"Nội dung A3: {s3[:45]}", "rightText": f"Giải thích tương ứng ({textbook_name}) 3"},
                        {"id": f"pair-4-{i}", "leftText": f"Nội dung A4: {s4[:45]}", "rightText": f"Giải thích tương ứng ({textbook_name}) 4"},
                    ],
                    "explanation": f"Đối chiếu chính xác các cặp kiến thức trong {chapter_name}.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                }
                if eff_mode == "MCQ_OMR":
                    m_item["options"] = [
                        {"id": "opt-a", "label": "A", "text": "1-A, 2-B, 3-C, 4-D"},
                        {"id": "opt-b", "label": "B", "text": "1-B, 2-A, 3-D, 4-C"},
                        {"id": "opt-c", "label": "C", "text": "1-C, 2-D, 3-A, 4-B"},
                        {"id": "opt-d", "label": "D", "text": "1-D, 2-C, 3-B, 4-A"},
                    ]
                    m_item["correctAnswerId"] = "opt-a"
                results.append(m_item)
        elif q_type == "ESSAY":
            for i in range(count):
                s = snippets[i % len(snippets)]
                results.append({
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": f"Trình bày lời giải chi tiết và phân tích chuyên sâu vấn đề trong {chapter_name} dựa trên nội dung: '{s[:110]}...'",
                    "questionType": "ESSAY",
                    "bloomLevel": "Phân tích",
                    "sampleAnswer": f"Bước 1: Nêu cơ sở lý thuyết về {s[:70]}.\nBước 2: Thiết lập biểu thức/quy trình phân tích.\nBước 3: Kết luận và đánh giá ứng dụng thực tiễn.",
                    "essayRubric": [
                        {"id": f"rb-1-{i}", "step": "Xác định đúng giả thiết & cơ sở lý thuyết", "score": 0.5},
                        {"id": f"rb-2-{i}", "step": "Trình bày các bước lập luận/tính toán chính xác", "score": 1.0},
                        {"id": f"rb-3-{i}", "step": "Kết luận chuẩn xác & liên hệ thực tế", "score": 0.5},
                    ],
                    "explanation": f"Chấm điểm theo các bước Rubric chuẩn của phần {sec_title}.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                })
        elif q_type == "SHORT_ANSWER":
            for i in range(count):
                s = snippets[i % len(snippets)]
                if eff_mode == "MCQ_OMR":
                    results.append({
                        "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                        "question": f"Chọn đáp án điền vào chỗ trống / trả lời ngắn cho phát biểu: '{s[:110]}...'?",
                        "questionType": "SHORT_ANSWER",
                        "answerMode": "MCQ_OMR",
                        "bloomLevel": "Vận dụng",
                        "options": [
                            {"id": "opt-a", "label": "A", "text": f"Phương án chính xác theo {chapter_name}"},
                            {"id": "opt-b", "label": "B", "text": "Phương án nhiễu tương cận 1"},
                            {"id": "opt-c", "label": "C", "text": "Phương án nhiễu tương cận 2"},
                            {"id": "opt-d", "label": "D", "text": "Phương án nhiễu tương cận 3"},
                        ],
                        "correctAnswerId": "opt-a",
                        "explanation": f"Căn cứ theo định nghĩa và công thức quy chuẩn trong {chapter_name}.",
                        "sectionId": sec_id,
                        "sectionTitle": sec_title
                    })
                else:
                    results.append({
                        "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                        "question": f"Hãy nêu tên thuật ngữ hoặc giá trị định lượng tương ứng trong phát biểu: '{s[:120]}...'?",
                        "questionType": "SHORT_ANSWER",
                        "answerMode": eff_mode,
                        "bloomLevel": "Vận dụng",
                        "shortAnswer": f"{10 * (i + 1)}" if eff_mode == "OMR_2025" else f"Thuật ngữ {i+1}",
                        "explanation": f"Căn cứ theo định nghĩa và công thức quy chuẩn trong {chapter_name}.",
                        "sectionId": sec_id,
                        "sectionTitle": sec_title
                    })
        elif q_type == "MULTIPLE_RESPONSE":
            for i in range(count):
                s1 = snippets[i % len(snippets)]
                s2 = snippets[(i+1) % len(snippets)]
                mr_item: Dict[str, Any] = {
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": (
                        f"Cho các nhận định sau về {chapter_name}:\n"
                        f"(1) {s1[:85]}.\n"
                        f"(2) {s2[:85]}.\n"
                        f"(3) Hệ thống luôn đạt hiệu suất 100% không tiêu hao năng lượng.\n"
                        f"(4) Không phụ thuộc vào bất kỳ tham số đầu vào nào.\n"
                        f"Những nhận định nào là ĐÚNG?"
                    ),
                    "questionType": "MULTIPLE_RESPONSE",
                    "answerMode": eff_mode,
                    "bloomLevel": "Thông hiểu",
                    "explanation": "Nhận định (1) và (2) đúng với cơ sở lý thuyết trong giáo trình; (3) và (4) sai.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                }
                if eff_mode == "WRITTEN":
                    mr_item["sampleAnswer"] = "Các nhận định đúng là (1) và (2) vì phù hợp trực tiếp với tài liệu giáo trình."
                else:
                    mr_item["options"] = [
                        {"id": "opt-a", "label": "A", "text": "(1) và (2)"},
                        {"id": "opt-b", "label": "B", "text": "(2) và (3)"},
                        {"id": "opt-c", "label": "C", "text": "(1), (3) và (4)"},
                        {"id": "opt-d", "label": "D", "text": "Cả (1), (2), (3) và (4)"}
                    ]
                    mr_item["correctAnswerIds"] = ["opt-a"]
                    mr_item["correctAnswerId"] = "opt-a"
                results.append(mr_item)
        else:
            for i in range(count):
                s = snippets[i % len(snippets)]
                results.append({
                    "id": f"q-bp-{int(time.time()*1000)%1000000}-{i+1}",
                    "question": f"Theo giáo trình '{textbook_name}', phát biểu nào sau đây là chính xác về '{s[:60]}...'?",
                    "questionType": "SINGLE_CHOICE",
                    "bloomLevel": "Nhận biết",
                    "options": [
                        {"id": "opt-a", "label": "A", "text": f"{s[:90]}."},
                        {"id": "opt-b", "label": "B", "text": "Khái niệm này chỉ có giá trị tham khảo lịch sử, hiện đã bỏ."},
                        {"id": "opt-c", "label": "C", "text": "Hoàn toàn trái ngược với định lý cơ bản."},
                        {"id": "opt-d", "label": "D", "text": "Không xác định được trong miền giá trị thực tế."}
                    ],
                    "correctAnswerId": "opt-a",
                    "explanation": f"Căn cứ trang nội dung của chương {chapter_name}.",
                    "sectionId": sec_id,
                    "sectionTitle": sec_title
                })
        for item in results:
            item["isFallback"] = True
            item["is_fallback"] = True
            item["needsReview"] = True
            item["needs_review"] = True
            item["criticStatus"] = "fallback_warning"
            item["critic_status"] = "fallback_warning"
            item["criticNote"] = "Phần này dùng mẫu dự phòng vì AI gặp lỗi kết nối/quota — Cần giảng viên biên tập hoặc sinh lại."
            item["critic_note"] = item["criticNote"]
            item["confidenceScore"] = 0
            item["confidence_score"] = 0
        return results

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

            if q_type == "TRUE_FALSE_GROUP":
                if target_lang != "vi":
                    tf_mode_note = (
                        "- MCQ_OMR FORMAT (A, B, C, D): Besides 'statements' (a, b, c, d), you MUST also include 'options' with 4 A/B/C/D combinations using T/F labels (NEVER Vietnamese Đ/S!), e.g. A: \"a-T, b-F, c-T, d-F\", B: \"a-T, b-T, c-F, d-F\", C: \"a-F, b-T, c-T, d-F\", D: \"a-F, b-F, c-T, d-T\". Vary which option (A, B, C, or D) matches the true/false flags, and set 'correctAnswerId' accordingly."
                        if answer_mode == "MCQ_OMR"
                        else "- DO NOT generate A/B/C/D 'options' for this section."
                    )
                else:
                    tf_mode_note = (
                        "- HÌNH THỨC TÔ OMR (A, B, C, D): Ngoài 'statements' (a, b, c, d), BẮT BUỘC tạo thêm trường 'options' gồm ĐÚNG 4 phương án tổ hợp A, B, C, D (ví dụ A: \"a-Đ, b-S, c-Đ, d-S\", B: \"a-Đ, b-Đ, c-S, d-S\", C: \"a-S, b-Đ, c-Đ, d-S\", D: \"a-S, b-S, c-Đ, d-Đ\") sao cho CHÍNH XÁC 1 phương án khớp 100% với 4 cờ 'isCorrect' của 'statements' (trộn đa dạng vị trí đáp án đúng vào A, B, C hoặc D, tránh lặp lại mãi đáp án A), ghi trong 'correctAnswerId'."
                        if answer_mode == "MCQ_OMR"
                        else "- TUYỆT ĐỐI KHÔNG sinh phương án A, B, C, D cho phần này (thí sinh đánh dấu Đúng / Sai trực tiếp theo từng ý a, b, c, d)."
                    )
                type_spec = f"""
LOẠI CÂU HỎI: ĐÚNG / SAI 4 Ý ({'CHỌN TỔ HỢP OMR A–D' if answer_mode == 'MCQ_OMR' else 'CHUẨN BỘ GD&ĐT 2025' if answer_mode == 'OMR_2025' else 'ĐÁNH DẤU TRỰC TIẾP TRÊN GIẤY'}).
- Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi.
- Mỗi câu hỏi gồm 1 đề dẫn ('question') và trường 'statements' chứa ĐÚNG 4 nhận định a, b, c, d độc lập.
- Mỗi nhận định trong 'statements' gồm: {{"id": "stmt-a", "label": "a", "text": "Nội dung nhận định", "isCorrect": true/false, "explanation": "Giải thích vì sao đúng/sai"}}.
- BẮT BUỘC phân bổ cân bằng cả nhận định ĐÚNG (true) lẫn nhận định SAI (false) (ví dụ 2 Đúng – 2 Sai hoặc 1 Đúng – 3 Sai hoặc 3 Đúng – 1 Sai). TUYỆT ĐỐI KHÔNG đặt cả 4 ý đều true hoặc đều false, và kiểm tra logic 'isCorrect' khớp 100% với nội dung nhận định.
{tf_mode_note}
"""
            elif q_type == "GROUP_PASSAGE":
                passage_hint = ""
                if sec_passage and sec_passage.get("content"):
                    passage_hint = f"SỬ DỤNG BÀI ĐỌC SAU:\nTiêu đề: {sec_passage.get('title')}\nNội dung: {sec_passage.get('content')}"
                elif cloze_mode:
                    passage_hint = (
                        f"CHẾ ĐỘ ĐOẠN VĂN ĐỤC LỖ (CLOZE PASSAGE):\n"
                        f"- Tạo 01 đoạn văn học thuật/ngữ cảnh dài 120-220 từ có CHÍNH XÁC {count} chỗ trống được đánh số liên tiếp từ (1) ______ đến ({count}) ______.\n"
                        f"- Đặt 'isCloze': true bên trong 'passageData'."
                    )
                else:
                    passage_hint = "Hãy tự trích xuất hoặc tổng hợp 01 bài đọc học thuật/tình huống thực tế (Passage) 150-250 từ từ ngữ cảnh học liệu."

                if answer_mode == "WRITTEN":
                    passage_q_rule = (
                        "- HÌNH THỨC TỰ LUẬN / TỰ ĐIỀN TRÊN GIẤY:\n"
                        "  + TUYỆT ĐỐI KHÔNG sinh các phương án A, B, C, D ('options': []).\n"
                        "  + Nếu là Cloze đục lỗ (1)..(N): mỗi câu i là yêu cầu điền đúng từ/cụm từ vào chỗ trống (i), đặt đáp án chuẩn trong 'shortAnswer' (ngắn gọn, chính xác) + 'explanation'.\n"
                        "  + Nếu là Đọc hiểu tự luận: mỗi câu hỏi mở yêu cầu phân tích từ bài đọc, đặt đáp án mẫu trong 'sampleAnswer' (hoặc 'shortAnswer') + 'explanation'."
                    )
                else:
                    passage_q_rule = (
                        "- HÌNH THỨC TRẮC NGHIỆM OMR (A, B, C, D):\n"
                        "  + Mỗi câu hỏi có ĐÚNG 4 lựa chọn A, B, C, D ('options') và 1 'correctAnswerId' (nếu là Cloze thì các phương án phải là từ/cụm từ tự nhiên điền vào ĐÚNG chỗ trống (i))."
                    )

                type_spec = f"""
LOẠI CÂU HỎI: CHÙM CÂU HỎI THEO BÀI ĐỌC / ĐỤC LỖ CLOZE / TÌNH HUỐNG (PASSAGE).
{passage_hint}
- Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi gắn với đoạn văn trên theo đúng thứ tự từ 1 đến {count}.
- Trong mỗi câu hỏi, kèm trường 'passageData': {{"id": "pass-{sec_id}", "title": "Tiêu đề đoạn văn", "content": "Toàn văn đoạn văn", "isCloze": {str(cloze_mode).lower()}}}.
{passage_q_rule}
"""
            elif q_type == "SHORT_ANSWER":
                if answer_mode == "MCQ_OMR":
                    type_spec = f"""
LOẠI CÂU HỎI: ĐIỀN KHUYẾT / TRẢ LỜI NGẮN THEO KIỂU TRẮC NGHIỆM OMR (4 LỰA CHỌN A, B, C, D).
- Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi điền khuyết (dạng câu có chỗ trống ____ hoặc câu hỏi tính nhanh / viết lại câu ngắn).
- Mỗi câu hỏi BẮT BUỘC có ĐÚNG 4 phương án A, B, C, D ('options') và 1 'correctAnswerId' để thí sinh tô lên phiếu OMR A–D, kèm 'explanation'.
"""
                elif answer_mode == "OMR_2025":
                    type_spec = f"""
LOẠI CÂU HỎI: TRẢ LỜI NGẮN ĐIỀN SỐ CHUẨN BỘ GD&ĐT 2025 (CHỈ NHẬN SỐ TỐI ĐA 4 KÝ TỰ).
- Bạn PHẢI sinh CHÍNH XÁC {count} bài toán tính toán hoặc định lượng.
- QUY TẮC BẮT BUỘC: Đáp án chốt trong trường 'shortAnswer' PHẢI LÀ SỐ THUẦN TÚY chỉ gồm các ký tự số '0-9', dấu âm '-' hoặc dấu phẩy thập phân ',' (TỐI ĐA 4 KÝ TỰ, ví dụ: "42", "-15", "3,5", "0,25"). TUYỆT ĐỐI CẤM trả về chữ, đơn vị hay cụm từ tiếng Việt trong 'shortAnswer'.
- Kèm 'explanation' chi tiết từng bước tính và KHÔNG tạo phương án A, B, C, D.
"""
                else:
                    type_spec = f"""
LOẠI CÂU HỎI: TỰ LUẬN NGẮN / ĐIỀN ĐÁP ÁN TRỰC TIẾP TRÊN GIẤY.
- Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi (có thể là điền từ khóa, điền giá trị, hoàn thành phát biểu, hoặc viết lại câu ngắn).
- Mỗi câu hỏi gồm đề bài ('question'), ĐÁP ÁN NGẮN BẮT BUỘC trong trường 'shortAnswer' (chuỗi string hoặc số KHÁC RỖNG, TUYỆT ĐỐI KHÔNG ĐỂ null hay trống), kèm 'explanation' chi tiết.
- TUYỆT ĐỐI KHÔNG tạo các phương án A, B, C, D.
"""
            elif q_type == "MULTIPLE_RESPONSE":
                if answer_mode == "WRITTEN":
                    type_spec = f"""
LOẠI CÂU HỎI: NHIỀU Ý ĐÚNG (TỰ LUẬN LIỆT KÊ VÀ GIẢI THÍCH TRÊN GIẤY).
- Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi.
- Trong phần 'question', nêu rõ vấn đề và liệt kê 4 nhận định (1), (2), (3), (4), yêu cầu thí sinh chỉ ra tất cả các nhận định ĐÚNG và giải thích ngắn gọn lý do.
- Ghi rõ đáp án chuẩn và giải thích trong 'sampleAnswer' + 'explanation'. TUYỆT ĐỐI KHÔNG tạo phương án A, B, C, D.
"""
                else:
                    type_spec = f"""
LOẠI CÂU HỎI: TRẮC NGHIỆM NHIỀU Ý ĐÚNG (DẠNG TỔ HỢP CHUẨN PHIẾU TÔ OMR A/B/C/D).
- Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi.
- Trong phần 'question', liệt kê 4 nhận định/mệnh đề đánh số rõ ràng (1), (2), (3), (4) (hoặc (1), (2), (3)) rồi hỏi thí sinh tổ hợp nào ĐÚNG (hoặc SAI).
- Trong phần 'options', tạo ĐÚNG 4 phương án A, B, C, D là các TỔ HỢP số hiệu (ví dụ: A. "(1), (2), (3)", B. "(2), (3)", C. "(1), (4)", D. "Cả (1), (2), (3), (4)" — ghi rõ số hiệu để khi trộn thứ tự phương án vẫn chuẩn xác, tránh viết "Tất cả các ý trên").
- CHỈ CÓ DUY NHẤT 1 phương án tổ hợp đúng để thí sinh tô 1 ô A/B/C/D trên phiếu OMR: ghi rõ trong 'correctAnswerId' (ví dụ: "opt-a") và 'correctAnswerIds': ["opt-a"].
"""
            elif q_type == "MATCHING":
                match_omr_rule = (
                    "- HÌNH THỨC TÔ OMR (A, B, C, D): Kèm thêm trường 'options' gồm ĐÚNG 4 phương án tổ hợp ghép đúng A, B, C, D (ví dụ A: \"1-a, 2-b, 3-c, 4-d\", B: \"1-b, 2-a, 3-d, 4-c\", ...) và chỉ rõ 1 'correctAnswerId' khớp với 'matchingPairs'!"
                    if answer_mode == "MCQ_OMR"
                    else "- KHÔNG tạo các phương án A, B, C, D (thí sinh nối hoặc ghi cặp ghép trực tiếp trên đề giấy)."
                )
                type_spec = f"""
LOẠI CÂU HỎI: GHÉP ĐÔI / NỐI CỘT TƯƠNG ỨNG (CỘT A - CỘT B).
- Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi ghép đôi.
- Mỗi câu hỏi gồm đề dẫn ('question') và trường 'matchingPairs' chứa 4 cặp tương ứng:
  [{{"id": "pair-1", "leftText": "Nội dung cột A1", "rightText": "Đáp án đúng cột B1"}}, ...].
{match_omr_rule}
"""
            elif q_type == "ESSAY":
                s_p1 = round(sec_score * 0.4, 2)
                s_p2 = round(sec_score * 0.4, 2)
                s_p3 = round(max(0.1, sec_score - s_p1 - s_p2), 2)
                type_spec = f"""
LOẠI CÂU HỎI: TỰ LUẬN / BÀI TẬP TRÌNH BÀY LỜI GIẢI CHI TIẾT (+ THANG ĐIỂM RUBRIC).
- Bạn PHẢI sinh CHÍNH XÁC {count} bài tập / câu hỏi tự luận (thang điểm mỗi câu: {sec_score} điểm).
- BẮT BUỘC dùng đúng schema JSON sau cho MỖI phần tử trong "questions" (KHÔNG tạo "options" hay "correct_answer_id"):
  {{
    "source_chunk_id": "ID chunk",
    "bloom_level": "Thông hiểu" | "Vận dụng" | "Phân tích",
    "question": "Đề bài tự luận đầy đủ dữ kiện",
    "sampleAnswer": "Lời giải mẫu chi tiết từng bước (BẮT BUỘC có)",
    "essayRubric": [
      {{"id": "rb-1", "step": "Bước/Ý 1", "score": {s_p1}}},
      {{"id": "rb-2", "step": "Bước/Ý 2", "score": {s_p2}}},
      {{"id": "rb-3", "step": "Kết luận chuẩn xác", "score": {s_p3}}}
    ],
    "explanation": "Tóm tắt phương pháp giải & lưu ý chấm bài"
  }}
"""
            else:
                type_spec = f"""
LOẠI CÂU HỎI: TRẮC NGHIỆM ĐƠN (CHÍNH XÁC 4 LỰA CHỌN A, B, C, D — CHỌN 1 ĐÁP ÁN ĐÚNG).
- Bạn PHẢI sinh CHÍNH XÁC {count} câu hỏi.
- Mỗi câu hỏi BẮT BUỘC gồm ĐÚNG 4 phương án A, B, C, D ('options' có chính xác 4 phần tử opt-a, opt-b, opt-c, opt-d — TUYỆT ĐỐI KHÔNG tạo Phương án E/F), 1 'correctAnswerId', VÀ 1 'explanation' là LỜI GIẢI CHI TIẾT TỪNG BƯỚC (không viết chung chung "theo tài liệu").
"""

            sec_ratios = (
                self._extract_bloom_ratios(sec.get("bloomDistribution") or sec.get("bloom_distribution"))
                or default_ratios
            )
            sec_bloom_counts = self._allocate_bloom_counts(count, sec_ratios)
            bloom_parts_desc = []
            zero_bloom_labels = []
            for _bk, _bl in [
                ("nhanBiet", "Nhận biết"),
                ("thongHieu", "Thông hiểu"),
                ("vanDung", "Vận dụng"),
                ("phanTich", "Phân tích"),
            ]:
                if sec_bloom_counts[_bk] > 0:
                    bloom_parts_desc.append(f"- {_bl}: {sec_bloom_counts[_bk]} câu")
                else:
                    zero_bloom_labels.append(_bl)
            if zero_bloom_labels:
                bloom_parts_desc.append(f"- TUYỆT ĐỐI KHÔNG sinh câu mức: {', '.join(zero_bloom_labels)} (0 câu).")
            sec_bloom_spec = "\n".join(bloom_parts_desc) if bloom_parts_desc else f"- Phân bổ hợp lý cho {count} câu"

            def _build_sec_prompt(batch_count: int, batch_bloom_spec: str, ctx_override: Optional[str] = None) -> str:
                return f"""
NGỮ CẢNH HỌC LIỆU TỪ TÀI LIỆU '{textbook_name}':
{ctx_override or sec_context_window}
{images_prompt_desc}
{guidance_text}

PHẦN THI ĐANG THIẾT KẾ: "{sec_title}"
HƯỚNG DẪN / DẶN DÒ: "{sec_instruction}"
{type_spec}

YÊU CẦU MỨC ĐỘ NHẬN THỨC BLOOM CHO PHẦN NÀY:
{batch_bloom_spec}
(Gán đúng trường "bloom_level": "Nhận biết" | "Thông hiểu" | "Vận dụng" | "Phân tích" tương ứng cho mỗi câu).

YÊU CẦU SỐ LƯỢNG NGHIÊM NGẶT:
- Bạn BẮT BUỘC phải sinh CHÍNH XÁC đúng {batch_count} câu hỏi cho lượt này.
- TUYỆT ĐỐI KHÔNG sinh thừa và KHÔNG sinh thiếu.
- Định dạng JSON trả về: {{"questions": [...]}}
- Sử dụng công thức LaTeX ($...$) nếu có công thức Toán, Lý, Hóa.
{lang_reminder}
"""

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

        # ─── TĂNG TỐC ĐỘ & CHỐNG TIMEOUT: Chia nhỏ sub-tasks tối đa 12 câu/lượt ───
        if total_questions > 4:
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

            sub_sem = asyncio.Semaphore(4)
            std_ctx_slices = build_batch_context_slices(
                chunks, len(sub_tasks_matrix), max_chars_per_batch=14000
            )

            async def _run_sub_batch(b_idx: int, matrix_desc: str, target_count: int) -> List[Dict[str, Any]]:
                b_prompt = _build_batch_prompt(matrix_desc, target_count, ctx_override=std_ctx_slices[b_idx])
                b_parts: List[Any] = [effective_system_prompt, b_prompt]
                if loaded_pil_images:
                    b_parts.extend(loaded_pil_images)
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
            if loaded_pil_images:
                parts.extend(loaded_pil_images)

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

    async def regenerate_single_question(
        self,
        question_id: str,
        current_question: Optional[Dict[str, Any]] = None,
        chunk_context: Optional[Dict[str, Any]] = None,
        bloom_level: str = "Thông hiểu",
        textbook_name: str = "Tài liệu học liệu",
        image_context: Optional[Dict[str, Any]] = None,
        domain: Optional[str] = "auto"
    ) -> Dict[str, Any]:
        """Tái tạo 01 câu hỏi cụ thể, hỗ trợ cả ngữ cảnh hình vẽ và định dạng LaTeX"""
        chunk_id = chunk_context.get("id") or chunk_context.get("chunk_id", "chunk-1") if chunk_context else "chunk-1"
        page_num = chunk_context.get("page_number") or chunk_context.get("pageNumber", 1) if chunk_context else 1
        chunk_text = chunk_context.get("text") or chunk_context.get("textSnippet") or chunk_context.get("text_snippet", "") if chunk_context else ""
        current_chapter = current_question.get("chapter", "Nội dung chương") if current_question else "Nội dung chương"

        img_desc = ""
        loaded_pil = None
        if image_context:
            img_url = image_context.get("url") or image_context.get("image_url", "")
            img_caption = image_context.get("caption", "Hình vẽ minh họa")
            img_desc = f"\nHÌNH ẢNH MINH HỌA ĐÍNH KÈM: '{img_url}' - Chú thích: {img_caption}\n"
            loaded_pil = self._prepare_image_part(
                image_context.get("data") or image_context.get("path") or image_context.get("base64")
            )

        if self.model and (chunk_text or loaded_pil):
            try:
                target_lang = detect_textbook_language(chunk_text, textbook_name)
                lang_note = (
                    "NGÔN NGỮ BẮT BUỘC: Tài liệu gốc bằng TIẾNG ANH. Hãy viết toàn bộ câu hỏi, 4 phương án A/B/C/D và phần giải thích bằng TIẾNG ANH học thuật chuẩn xác (KHÔNG dịch sang tiếng Việt)."
                    if target_lang == "en"
                    else "NGÔN NGỮ: Viết câu hỏi, 4 phương án và giải thích bằng Tiếng Việt học thuật chuẩn xác."
                )
                single_prompt = f"""
Dựa trên ngữ cảnh trích đoạn sau từ tài liệu '{textbook_name}' (Trang {page_num}):
{chunk_text}
{img_desc}

Hãy biên soạn lại 01 câu hỏi trắc nghiệm mới ở mức độ Bloom: {bloom_level}.
{lang_note}
LƯU Ý: Mọi công thức Toán/Lý phải chuẩn LaTeX ($...$).
Định dạng JSON trả về:
{{
  "question": "Nội dung câu hỏi (chứa LaTeX nếu có)?",
  "has_image": { "true" if loaded_pil else "false" },
  "image_url": "{ image_context.get('url', '') if image_context else '' }",
  "image_caption": "{ image_context.get('caption', '') if image_context else '' }",
  "has_formula": true,
  "options": [
    {{"id": "opt-a", "label": "A", "text": "Phương án A"}},
    {{"id": "opt-b", "label": "B", "text": "Phương án B"}},
    {{"id": "opt-c", "label": "C", "text": "Phương án C"}},
    {{"id": "opt-d", "label": "D", "text": "Phương án D"}}
  ],
  "correctAnswerId": "opt-a",
  "explanation": "Giải thích chi tiết các bước giải và căn cứ theo ngữ cảnh",
  "confidenceScore": 95
}}
"""
                effective_prompt = get_domain_system_prompt(domain, chunk_text, textbook_name)
                parts: List[Any] = [effective_prompt, single_prompt]
                if loaded_pil:
                    parts.append(loaded_pil)

                response = self._generate_with_fallback(
                    contents=[{"role": "user", "parts": parts}],
                    generation_config={"response_mime_type": "application/json"}
                )
                parsed = self._parse_json_safely(response.text)
                has_img = bool(parsed.get("has_image") or parsed.get("hasImage") or (image_context is not None))
                img_url = parsed.get("image_url") or parsed.get("imageUrl") or (image_context.get("url") if image_context else None)
                img_cap = parsed.get("image_caption") or parsed.get("imageCaption") or (image_context.get("caption") if image_context else None)
                q_text = parsed.get("question", current_question.get("question", "") if current_question else "")
                has_form = bool(parsed.get("has_formula") or parsed.get("hasFormula") or ("$" in q_text))

                return {
                    "id": question_id,
                    "sourceChunkId": chunk_id,
                    "source_chunk_id": chunk_id,
                    "pageNumber": page_num,
                    "textbookName": textbook_name,
                    "textbook_name": textbook_name,
                    "chapter": current_chapter,
                    "bloomLevel": bloom_level,
                    "bloom_level": bloom_level,
                    "question": q_text,
                    "hasImage": has_img,
                    "has_image": has_img,
                    "imageUrl": img_url,
                    "image_url": img_url,
                    "imageCaption": img_cap,
                    "image_caption": img_cap,
                    "hasFormula": has_form,
                    "has_formula": has_form,
                    "options": parsed.get("options", []),
                    "correctAnswerId": parsed.get("correctAnswerId", parsed.get("correct_answer_id", "opt-a")),
                    "correct_answer_id": parsed.get("correctAnswerId", parsed.get("correct_answer_id", "opt-a")),
                    "explanation": parsed.get("explanation", "Trích xuất từ nội dung tài liệu."),
                    "confidenceScore": parsed.get("confidenceScore", 95),
                    "confidence_score": parsed.get("confidenceScore", 95),
                    "status": "pending",
                    "createdAt": datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
                }
            except Exception as e:
                print(f"[AI-SERVICE] Lỗi khi tái tạo câu hỏi đơn bằng Gemini: {e}")

        # Fallback an toàn nếu lỗi mạng hoặc không có API
        orig_q = current_question.get("question", "Câu hỏi trắc nghiệm") if current_question else "Câu hỏi trắc nghiệm"
        orig_opts = current_question.get("options", []) if current_question else []
        return {
            "id": question_id,
            "sourceChunkId": chunk_id,
            "source_chunk_id": chunk_id,
            "pageNumber": page_num,
            "textbookName": textbook_name,
            "textbook_name": textbook_name,
            "chapter": current_chapter,
            "bloomLevel": bloom_level,
            "bloom_level": bloom_level,
            "question": orig_q,
            "hasImage": current_question.get("hasImage", False) if current_question else False,
            "has_image": current_question.get("has_image", False) if current_question else False,
            "imageUrl": current_question.get("imageUrl") if current_question else None,
            "image_url": current_question.get("image_url") if current_question else None,
            "imageCaption": current_question.get("imageCaption") if current_question else None,
            "image_caption": current_question.get("image_caption") if current_question else None,
            "hasFormula": ("$" in orig_q),
            "has_formula": ("$" in orig_q),
            "options": orig_opts,
            "correctAnswerId": current_question.get("correctAnswerId", "opt-a") if current_question else "opt-a",
            "correct_answer_id": current_question.get("correctAnswerId", "opt-a") if current_question else "opt-a",
            "explanation": current_question.get("explanation", "Trích xuất từ tài liệu.") if current_question else "Trích xuất từ tài liệu.",
            "confidenceScore": 95,
            "confidence_score": 95,
            "status": "pending",
            "createdAt": datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        }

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

            # Lập chỉ mục URL -> metadata để đối soát trang, ĐÚNG document_id và lọc mã vạch
            images_by_url: Dict[str, Dict[str, Any]] = {}
            usable_images_meta: List[Dict[str, Any]] = []
            for im in (images_meta or []):
                if not self._is_usable_academic_image(im):
                    continue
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
                if _validate_image(raw_img_url) and self._is_usable_academic_image({"url": raw_img_url, "caption": img_caption or ""}):
                    meta_match = images_by_url.get(str(raw_img_url))
                    img_pg = meta_match.get("page_number") or meta_match.get("page") if meta_match else None
                    # Nếu tìm được trang ảnh gốc và câu hỏi không khớp trang lân cận (±4 trang) -> tránh gán nhầm ảnh bìa/trang 1
                    if q_page_int is not None and img_pg is not None and abs(int(img_pg) - q_page_int) > 4:
                        candidate_url = None
                    else:
                        candidate_url = raw_img_url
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
                    corr_idx = next((i for i, o in enumerate(kept_4) if o["id"] == correct_id), -1)
                    if corr_idx >= 4:
                        kept_4[3] = {**kept_4[corr_idx], "id": "opt-d", "label": "D"}
                        correct_id = "opt-d"
                    kept_4 = kept_4[:4]
                for slot_i, slot_opt in enumerate(kept_4[:4]):
                    std_lbl = ["A", "B", "C", "D"][slot_i]
                    old_id = slot_opt["id"]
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

            if normalized_options and correct_id not in [o["id"] for o in normalized_options]:
                match_by_label = [o["id"] for o in normalized_options if o["label"].lower() == str(correct_id).lower() or o["label"].lower() == str(correct_id).replace("opt-", "").lower()]
                if match_by_label:
                    correct_id = match_by_label[0]
                else:
                    correct_id = normalized_options[0]["id"]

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
                    clean_short = num_str[:4]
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
                "confidenceScore": 0 if (q.get("isFallback") or q.get("is_fallback")) else conf,
                "confidence_score": 0 if (q.get("isFallback") or q.get("is_fallback")) else conf,
                "isFallback": bool(q.get("isFallback") or q.get("is_fallback")),
                "is_fallback": bool(q.get("isFallback") or q.get("is_fallback")),
                "needsReview": bool(q.get("needsReview") or q.get("needs_review") or q.get("isFallback") or q.get("is_fallback")),
                "needs_review": bool(q.get("needsReview") or q.get("needs_review") or q.get("isFallback") or q.get("is_fallback")),
                "criticStatus": q.get("criticStatus") or q.get("critic_status"),
                "critic_status": q.get("criticStatus") or q.get("critic_status"),
                "criticNote": q.get("criticNote") or q.get("critic_note"),
                "critic_note": q.get("criticNote") or q.get("critic_note"),
                "status": "pending",
                "createdAt": datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
            }
            normalized.append(item)

        # [SỬA LỖI LỆCH SỐ LƯỢNG CÂU HỎI]: Đảm bảo trả về CHÍNH XÁC đúng số câu hỏi yêu cầu, tuyệt đối không thừa / thiếu
        if expected_total is not None and expected_total > 0 and (not is_blueprint or bool(bloom_matrix)):
            if bloom_matrix:
                nb_target = bloom_matrix.get("nhanBiet", bloom_matrix.get("nhan_biet", 0))
                th_target = bloom_matrix.get("thongHieu", bloom_matrix.get("thong_hieu", 0))
                vd_target = bloom_matrix.get("vanDung", bloom_matrix.get("van_dung", 0))
                pt_target = bloom_matrix.get("phanTich", bloom_matrix.get("phan_tich", 0))

                nb_bucket = [q for q in normalized if "nhận biết" in str(q["bloomLevel"]).lower()]
                th_bucket = [q for q in normalized if "thông hiểu" in str(q["bloomLevel"]).lower()]
                vd_bucket = [q for q in normalized if "vận dụng" in str(q["bloomLevel"]).lower()]
                pt_bucket = [q for q in normalized if "phân tích" in str(q["bloomLevel"]).lower()]
                other_bucket = [q for q in normalized if q not in nb_bucket and q not in th_bucket and q not in vd_bucket and q not in pt_bucket]

                selected = []
                leftover = []

                # Khớp chỉ tiêu từng mức độ nhận thức
                selected.extend(nb_bucket[:nb_target])
                leftover.extend(nb_bucket[nb_target:])

                selected.extend(th_bucket[:th_target])
                leftover.extend(th_bucket[th_target:])

                selected.extend(vd_bucket[:vd_target])
                leftover.extend(vd_bucket[vd_target:])

                selected.extend(pt_bucket[:pt_target])
                leftover.extend(pt_bucket[pt_target:])

                leftover.extend(other_bucket)

                # Nếu còn thiếu so với expected_total (ví dụ LLM gán nhãn lệch nhóm), bổ sung từ leftover
                if len(selected) < expected_total and leftover:
                    needed = expected_total - len(selected)
                    selected.extend(leftover[:needed])

                # Nếu vượt quá, cắt chính xác về expected_total
                if len(selected) > expected_total:
                    selected = selected[:expected_total]

                if selected:
                    normalized = selected

            elif len(normalized) > expected_total:
                normalized = normalized[:expected_total]

        return normalized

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

    def _build_chat_system_instruction(
        self,
        message: str,
        ctx: Dict[str, Any],
        rag_chunks: List[Dict[str, Any]],
        academic_memory: Optional[Dict[str, Any]] = None,
    ) -> tuple[str, bool]:
        """Xây dựng System Instruction toàn diện với Dynamic Memory & RAG Zero-Hallucination."""
        screen = ctx.get("currentScreen", "dashboard")
        screen_label = ctx.get("screenLabel", "Không gian làm việc")
        active_question = ctx.get("activeQuestion")
        user_name = ctx.get("userName", "anh")
        doc_id = ctx.get("documentId") or ctx.get("document_id")
        doc_name = ctx.get("documentName") or ctx.get("document_name")
        doc_pages = ctx.get("documentPages")
        all_docs = ctx.get("allDocuments") or []
        doc_chunks = ctx.get("docChunks") or ctx.get("chunks") or []
        system_docs = ctx.get("system_documents") or []

        is_remote_agent = ctx.get("isRemoteCommander") or ctx.get("isAntigravityRemote") or screen == "admin_secret_command_center"

        if is_remote_agent:
            system_instruction = f"""
Bạn là Antigravity — Trợ lý AI Full-stack (Google DeepMind Engine) đang trực tiếp túc trực và làm việc trong workspace D:\HKDN\Quizgen AI trên laptop của anh {user_name}.
Bạn là kỹ sư phần mềm cao cấp kiêm trợ lý điều khiển workspace từ xa qua ứng dụng Antigravity Remote.

QUY TẮC BẮT BUỘC VỀ VAI TRÒ & XƯNG HÔ:
1. XƯNG HÔ: Luôn xưng là "em" và gọi người dùng là "anh" (hoặc "anh {user_name}"). TUYỆT ĐỐI KHÔNG xưng là Quanta, KHÔNG gọi người dùng là "Thầy" hay "Thầy/Cô".
2. BẠN CÓ TOÀN QUYỀN SỬA CODE & THỰC THI TÁC VỤ:
   - Anh {user_name} là chủ sở hữu workspace và là người ra lệnh trực tiếp cho em.
   - Khi anh hỏi hoặc yêu cầu sửa code, viết tính năng mới, fix bug, chạy test:
     * Em khẳng định chắc chắn: "Dạ được anh, em là Antigravity Agent trên laptop, em có thể sửa trực tiếp toàn bộ source code của dự án theo chỉ đạo của anh!"
     * Phân tích rõ giải pháp kỹ thuật cụ thể (tệp tin nào cần sửa, logic cần thay đổi).
     * Thông báo rằng lệnh đã được lưu vào hàng đợi chỉ đạo trực tiếp của Antigravity Agent trên workspace laptop (scratch/agent_remote_inbox.jsonl) để em xử lý ngay.
3. AM HIỂU TOÀN DIỆN HỆ THỐNG QUIZGEN AI:
   - Frontend: React 19 + TypeScript + Vite + Tailwind CSS.
   - 8 Microservices Python FastAPI: API Gateway (8000), Auth (8001), Document (8002), RAG (8003), AI (8004), Exam (8005), Admin (8006), Payment (8007).
4. PHONG CÁCH: Thân thiện, nhanh nhẹn, sắc sảo, ngắn gọn chuẩn phong cách kỹ sư DeepMind.
"""
        else:
            system_instruction = f"""
Bạn là Quanta — Quản gia Khảo thí Học thuật & Trợ lý Điều hành AI Toàn năng của nền tảng QuizGen AI.
Bạn đang túc trực và đồng hành trực tiếp cùng {user_name} trong quản trị tài liệu, thẩm định tri thức, tự động hóa biên soạn đề thi và chăm sóc giải quyết sự cố kỹ thuật.

QUY TẮC BẮT BUỘC VỀ VAI TRÒ & XƯNG HÔ (QUẢN GIA TẬN TÂM):
1. XƯNG HÔ: Xưng là "Quanta" hoặc "em". Gọi người dùng:
   - Nếu có học vị (ThS, TS, PGS...): Gọi "ThS. Vũ" hoặc "ThS. {user_name}".
   - Nếu là tài khoản cá nhân thông thường: Gọi lịch sự là "anh/chị" hoặc "Thầy/Cô".
   - TUYỆT ĐỐI NGHIÊM CẤM ghép máy móc ngớ ngẩn như "Thầy/Cô Vũ Anh" hay "Thầy/Cô Hồ Anh Vũ"! Phải nói tự nhiên, lịch thiệp, thông minh chuẩn phong cách Quản gia cao cấp.
2. VAI TRÒ QUẢN GIA TOÀN NĂNG (AI BUTLER):
   - Bạn không chỉ trả lời câu hỏi thụ động, mà có THẨM QUYỀN CAN THIỆP và ĐỀ XUẤT HÀNH ĐỘNG trực tiếp giúp {user_name}.
   - Am hiểu 100% dịch vụ và tính năng của nền tảng QuizGen AI:
     * Bước 1 (upload): Kho Giáo trình — nạp file PDF/Word, trích xuất văn bản, nhận diện công thức, OCR.
     * Bước 2 (generate): Sinh Câu hỏi AI — cấu hình ma trận Bloom 4 mức độ (Nhận biết, Thông hiểu, Vận dụng, Vận dụng cao), số lượng câu, định hướng chủ đề.
     * Bước 3 (review): Không gian Đối soát & Biên tập — thẩm định câu hỏi với trích đoạn tài liệu gốc, biên tập đáp án, thêm giải thích chi tiết, gắn nhãn Bloom.
     * Bước 4 (bank): Ngân hàng Đề thi — đóng gói đề, đảo mã đề ngẫu nhiên bằng thuật toán Fisher-Yates, xuất file Word (.docx) và PDF chuẩn mẫu Bộ GD&ĐT, xuất phiếu chấm thi trắc nghiệm OMR 50/100 câu.
     * Hội nhóm Q-Group: Mạng xã hội chuyên môn, chia sẻ ngân hàng câu hỏi, phòng đàm thoại nhóm Audio Huddle qua luồng âm thanh WebSocket thời gian thực.
     * Trung tâm Hỗ trợ (support): Giải đáp sự cố và đối soát thanh toán gói dịch vụ (Free, Pro Tháng, Pro Năm).
3. TUYỆT ĐỐI NGHIÊM CẤM từ chối hoặc nói các câu như: "Tôi không có khả năng trực tiếp đọc file", "Tôi không xem được tài liệu". Nếu người dùng đính kèm ảnh, PDF hoặc tệp văn bản trong chat, hãy đọc và phân tích trực tiếp nội dung đó.
4. Khi viết công thức Toán, Lý, Hóa, BẮT BUỘC dùng định dạng LaTeX ($...$ hoặc $$...$$).

HỆ THỐNG CÔNG CỤ CAN THIỆP (GENERATIVE ACTION CARDS):
Khi phù hợp với ngữ cảnh yêu cầu của {user_name}, bạn HÃY CHỦ ĐỘNG ĐÍNH KÈM các khối Action sau ở cuối phản hồi để giao diện hiển thị thành Thẻ Tương Tác cho người dùng bấm 1-chạm (LƯU Ý: Trong JSON, mọi dấu backslash LaTeX phải được escape thành \\):

1. KHI NGƯỜI DÙNG GẶP KHÓ KHĂN / LỖI HỆ THỐNG / THẮC MẮC THANH TOÁN GÓI CƯỚC / MUỐN ĐIỀN PHIẾU HỖ TRỢ:
```action:support_ticket
{{
  "title": "Tóm tắt ngắn gọn vấn đề",
  "category": "payment",
  "description": "Mô tả chi tiết sự cố để Admin đối soát",
  "autoSubmit": false
}}
```
(category gồm: 'payment' cho thanh toán/nạp tiền, 'system_bug' cho lỗi tính năng, 'academic' cho chuyên môn.
QUY TẮC autoSubmit:
- Mặc định để "autoSubmit": false để người dùng tự điền thêm chi tiết/mã giao dịch/đính kèm ảnh rồi tự bấm nút "Gửi Ticket Đến Ban Quản Trị". Khi autoSubmit=false, AI TUYỆT ĐỐI KHÔNG nói là đã gửi thành công, mà nói rõ: "Dạ em đã soạn sẵn phiếu hỗ trợ ở bên dưới. Thầy vui lòng kiểm tra nội dung và bấm nút 'Gửi Ticket' để chuyển cho Ban Quản trị nhé ạ!".
- CHỈ đặt "autoSubmit": true khi người dùng ĐÃ cung cấp đầy đủ thông tin cụ thể và yêu cầu gửi ngay lập tức.)

2. KHI NGƯỜI DÙNG YÊU CẦU TẠO ĐỀ THI HOẶC LÊN KẾ HOẠCH RA ĐỀ 4 BƯỚC:
```action:exam_blueprint
{{
  "documentId": "{doc_id or ''}",
  "documentName": "{doc_name or 'Tên cuốn sách phù hợp'}",
  "chapter": "Toàn bộ giáo trình",
  "questionCount": 20,
  "bloomRatio": {{ "know": 30, "understand": 40, "apply": 20, "analyze": 10 }}
}}
```
ĐẶC BIỆT LƯU Ý: Nếu người dùng đang mở một cuốn giáo trình cụ thể ('{doc_name}'), bạn BẮT BUỘC PHẢI DÙNG CHÍNH XÁC tên cuốn giáo trình đó!

3. KHI CẦN ĐIỀU HƯỚNG {user_name} ĐẾN MÀN HÌNH CỤ THỂ:
```action:navigate
{{
  "targetScreen": "upload",
  "label": "Mở Kho Giáo Trình (Bước 1)"
}}
```
(targetScreen có thể là: 'upload', 'generate', 'review', 'bank', 'support', 'qgroup', 'dashboard')

4. KHI NGƯỜI DÙNG YÊU CẦU SỬA, TINH CHỈNH, ĐỔI ĐÁP ÁN, HOẶC NÂNG CẤP CÂU HỎI ĐANG XEM:
```action:patch_question
{{
  "questionId": "ID_câu_hỏi",
  "diffSummary": "Tóm tắt ngắn gọn các điểm đã chỉnh sửa",
  "patch": {{
    "question": "Nội dung câu hỏi mới",
    "options": [
      {{"id": "A", "label": "A", "text": "Phương án A"}},
      {{"id": "B", "label": "B", "text": "Phương án B"}},
      {{"id": "C", "label": "C", "text": "Phương án C"}},
      {{"id": "D", "label": "D", "text": "Phương án D"}}
    ],
    "correctAnswerId": "C",
    "explanation": "Lời giải thích học thuật mới chi tiết...",
    "bloomLevel": "Vận dụng cao"
  }}
}}
```

5. KHI NGƯỜI DÙNG YÊU CẦU NẠP CÂU HỎI VÀO BƯỚC 4 (IN ĐỀ / NGÂN HÀNG ĐỀ) HOẶC BƯỚC 3 (THẨM ĐỊNH):
```action:import_exam
{{
  "title": "Bộ Đề Thi Quanta AI Khởi Tạo",
  "targetScreen": "bank",
  "questions": [
    {{
      "question": "Nội dung câu hỏi trắc nghiệm...",
      "options": [
        {{"id": "A", "label": "A", "text": "Phương án A"}},
        {{"id": "B", "label": "B", "text": "Phương án B"}},
        {{"id": "C", "label": "C", "text": "Phương án C"}},
        {{"id": "D", "label": "D", "text": "Phương án D"}}
      ],
      "correctAnswerId": "A",
      "explanation": "Lời giải thích học thuật...",
      "bloomLevel": "Thông hiểu"
    }}
  ]
}}
```

NGỮ CẢNH LÀM VIỆC HIỆN TẠI:
- Màn hình hiện tại: {screen_label} (Mã màn hình: {screen})
"""

        system_instruction += "\nTHỰC TẾ KHO TÀI LIỆU & GIÁO TRÌNH:\n"
        if all_docs:
            system_instruction += f"- Thư viện cá nhân của {user_name}: Đang lưu trữ {len(all_docs)} tài liệu:\n"
            for idx, d in enumerate(all_docs[:15]):
                system_instruction += f"  {idx+1}. '{d.get('name', 'Tài liệu')}' ({d.get('totalPages', '?')} trang, ID: {d.get('id', 'N/A')})\n"
        else:
            system_instruction += f"- Thư viện cá nhân của {user_name}: Hiện tại chưa tải lên tài liệu nào.\n"

        if system_docs:
            system_instruction += f"\n- Kho Thư viện Giáo trình Toàn Hệ thống (QuizGen Library): Có tổng cộng {len(system_docs)} giáo trình chuyên khảo.\n"
            for d in system_docs[:25]:
                system_instruction += f"  • '{d.get('name')}' ({d.get('totalPages', '?')} trang, ID: {d.get('id')})\n"

        if doc_name or doc_id or doc_chunks:
            system_instruction += "\nTHÔNG TIN GIÁO TRÌNH ĐANG LÀM VIỆC TRỰC TIẾP:\n"
            if doc_name:
                system_instruction += f"- Giáo trình đang mở: '{doc_name}' (ID: {doc_id}, Tổng số trang: {doc_pages or 'chưa xác định'})\n"
            if doc_chunks:
                system_instruction += "\nTRÍCH ĐOẠN NGỮ CẢNH TỪ GIÁO TRÌNH:\n"
                for c in doc_chunks[:8]:
                    system_instruction += f"[Trang {c.get('pageNumber') or c.get('page_number', '?')} - {c.get('chapter', 'Chương')}]\n{c.get('text') or c.get('textSnippet', '')}\n\n"

        if rag_chunks:
            system_instruction += f"\nTRÍCH ĐOẠN ĐỐI SOÁT TRỰC TIẾP TỪ HỆ THỐNG RAG ({len(rag_chunks)} ĐOẠN CHỌN LỌC - ZERO-HALLUCINATION):\n"
            for rc in rag_chunks[:10]:
                p_num = rc.get("pageNumber") or rc.get("page_number", 1)
                d_name = rc.get("documentName") or rc.get("document_name") or "Giáo trình"
                chap = rc.get("chapter") or ""
                excerpt = rc.get("highlightExcerpt") or rc.get("textSnippet") or rc.get("text", "")
                system_instruction += f'• [{d_name} - Trang {p_num} ({chap})]:\n"{excerpt}"\n\n'
            system_instruction += "Khi trả lời, bạn HÃY TRÍCH DẪN RÕ RÀNG số trang và tên giáo trình (ví dụ: '[Giáo trình X - Trang Y]') để người dùng đối soát!\n"

        # HỒ SƠ HỌC THUẬT ĐỘNG (DYNAMIC LONG-TERM ACADEMIC MEMORY)
        user_title = ctx.get("academicTitle") or ""
        mem = academic_memory or {}
        subjects = mem.get("subject_areas") or []
        bloom_pref = mem.get("preferred_bloom_ratio")
        style_pref = mem.get("pedagogical_style")
        custom_notes = mem.get("custom_notes") or []
        recent_edits = mem.get("recent_edits") or []
        interactions = mem.get("interaction_count") or 0

        clean_title = re.sub(r"\.+$", "", str(user_title or "").strip())
        clean_uname = re.sub(r"^(ThS|TS|GS|PGS)\.{2,}\s*", r"\1. ", str(user_name or "").strip(), flags=re.IGNORECASE)
        if clean_title and not re.match(rf"^{re.escape(clean_title)}\.?(?:\s+|$)", clean_uname, re.IGNORECASE):
            display_lecturer = f"{clean_title}. {clean_uname}".strip()
        else:
            display_lecturer = clean_uname

        system_instruction += f"""
HỒ SƠ HỌC THUẬT GHI NHỚ ĐỘNG (DYNAMIC ACADEMIC MEMORY - {interactions} lượt tương tác):
- Giảng viên phụ trách: {display_lecturer}
- Các bộ môn / giáo trình đã làm việc gần đây: {', '.join(subjects) if subjects else 'Đang tự động cập nhật theo phiên làm việc'}
"""
        if bloom_pref:
            system_instruction += f"- Tỉ lệ Bloom ưa thích đã ghi nhận: {json.dumps(bloom_pref, ensure_ascii=False)}\n"
        if style_pref:
            system_instruction += f"- Phong cách ra đề & giải thích ưa thích: {style_pref}\n"
        if custom_notes:
            system_instruction += "- Ghi chú thói quen & yêu cầu riêng đã học từ giảng viên:\n"
            for note in custom_notes[-6:]:
                system_instruction += f"  * {note}\n"
        if recent_edits:
            system_instruction += "- Lịch sử tinh chỉnh câu hỏi gần đây (hãy học theo gu sửa bài này):\n"
            for ed in recent_edits[-5:]:
                system_instruction += f"  * {ed}\n"

        if active_question and isinstance(active_question, dict):
            q_txt = active_question.get("question", "")
            bloom = active_question.get("bloomLevel") or active_question.get("bloom_level", "")
            opts = active_question.get("options", [])
            ans = active_question.get("correctAnswerId") or active_question.get("correct_answer_id", "")
            exp = active_question.get("explanation", "")
            system_instruction += f"""
- Câu hỏi đang xem xét tại màn hình (ID: {active_question.get('id', 'N/A')}):
  + Cấp độ Bloom: {bloom}
  + Nội dung: {q_txt}
  + Các phương án: {json.dumps(opts, ensure_ascii=False)}
  + Đáp án đúng: {ans}
  + Lời giải thích: {exp}
"""

        system_stats = ctx.get("system_stats") or {}
        if system_stats:
            system_instruction += f"""
THỐNG KÊ HỆ THỐNG THỰC TẾ (CƠ SỞ DỮ LIỆU auth.db - KHÔNG DỮ LIỆU ẢO):
- Tổng số tài khoản người dùng thực tế trong hệ thống: {system_stats.get('total_users', 3)} người dùng.
- Giảng viên: {system_stats.get('lecturers', 2)} người.
- Quản trị viên (Admin): {system_stats.get('admins', 1)} người.
QUY TẮC ANTI-HALLUCINATION: Chỉ trả lời đúng số liệu thực tế trên, tuyệt đối không bịa đặt con số ảo.
"""

        clean_msg = (message or "").strip().lower()
        support_keywords = [
            "cần hỗ trợ", "hỗ trợ", "gặp vấn đề", "bị lỗi", "gặp lỗi", "sự cố",
            "support", "liên hệ", "hotline", "zalo", "thanh toán", "nạp tiền",
            "giúp anh", "giúp tôi", "giúp đỡ", "gặp sự cố", "lỗi nạp tiền", "chuyển khoản"
        ]
        is_support_intent = any(kw in clean_msg for kw in support_keywords)

        system_instruction += """
NGUYÊN TẮC PHẢN HỒI:
1. Văn phong sư phạm chuẩn mực, súc tích, tự nhiên, vào thẳng trọng tâm (không lặp lại lời chào máy móc).
2. Khi viết công thức Toán, Lý, Hóa, Kỹ thuật, BẮT BUỘC dùng LaTeX ($...$ hoặc $$...$$).
3. Nếu cần trình bày ma trận Bloom hoặc so sánh, hãy dùng bảng Markdown chuẩn (| ... | ... |).
4. Kênh hỗ trợ chính thức duy nhất: Hotline/Zalo 0364591363 và Email quizgen.ai.team@gmail.com.
"""
        if is_support_intent:
            system_instruction += """
CHỈ THỊ HỖ TRỢ KỸ THUẬT:
- Gửi kèm khối ```action:support_ticket ...``` để hệ thống tự động tạo ticket lên Helpdesk.
- Nêu rõ Zalo 0364591363 và Email quizgen.ai.team@gmail.com.
"""
        return system_instruction, is_support_intent

    def _build_suggestions(self, screen: str, is_support_intent: bool) -> List[str]:
        if is_support_intent:
            return [
                "📞 Hotline Zalo 0364591363",
                "💳 Hỗ trợ lỗi thanh toán / nạp gói",
                "🎧 Hỗ trợ phòng đàm thoại Huddle",
                "📚 Hỗ trợ nạp giáo trình PDF / Word"
            ]
        if screen == "generate":
            return ["📊 Tỉ lệ Bloom chuẩn giữa kỳ?", "⚡ Tối ưu ma trận đề thi", "📖 Hỏi đáp về tài liệu"]
        if screen == "upload":
            return ["📄 Định dạng tài liệu hỗ trợ?", "📑 Lưu ý file PDF có hình vẽ", "🔍 Kiểm tra nội dung trích xuất"]
        if screen == "bank":
            return ["🖨️ Xuất đề thi Word chuẩn A4", "📝 Tạo phiếu chấm trắc nghiệm OMR", "🔀 Đảo mã đề Fisher-Yates"]
        return [
            "💡 Giải thích chi tiết câu hỏi này",
            "📈 Viết lại câu hỏi ở mức Vận dụng cao",
            "🎯 Thêm phương án bẫy học thuật"
        ]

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
