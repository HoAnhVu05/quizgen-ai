# -*- coding: utf-8 -*-
"""QuestionGenerator key rotation, fallback, and image part mixin."""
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
from .generator_client import (MAX_KEY_PROBES_PER_MODEL, _GEN_CLIENT_CACHE, _GEN_CONFIG_LOCK, _GEN_CONGESTED_MODELS, _GEN_MODEL_COOLDOWN_UNTIL, _ROOT_ENV_FILE, _RUN_METRICS_VAR, _build_generate_config, _normalize_genai_contents, get_genai_client_for_key, key_fingerprint, parse_gemini_keys_from_env_file)

class _GeneratorRuntimeMixin:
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
        if err_kind in ("rate_limit", "not_found", "auth_key_error"):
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
