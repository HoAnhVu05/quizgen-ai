# -*- coding: utf-8 -*-
"""QuizGen AI QuestionGenerator facade composing focused mixins."""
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
from .generator_blueprint import _GeneratorBlueprintMixin
from .generator_client import (MAX_KEY_PROBES_PER_MODEL, _GEN_CLIENT_CACHE, _GEN_CONFIG_LOCK, _GEN_CONGESTED_MODELS, _GEN_MODEL_COOLDOWN_UNTIL, _ROOT_ENV_FILE, _RUN_METRICS_VAR, _build_generate_config, _normalize_genai_contents, _to_genai_part, get_genai_client_for_key, key_fingerprint, parse_gemini_keys_from_env_file)
from .generator_context import _GeneratorContextMixin
from .generator_regen import _GeneratorRegenMixin
from .generator_copilot import _GeneratorCopilotMixin
from .generator_copilot_prompt import _GeneratorCopilotPromptMixin
from .generator_fallback import _GeneratorFallbackMixin
from .generator_media import _GeneratorMediaMixin
from .generator_normalizer import _GeneratorNormalizerMixin
from .generator_runtime import _GeneratorRuntimeMixin


class QuestionGenerator(
    _GeneratorRuntimeMixin, _GeneratorMediaMixin, _GeneratorFallbackMixin,
    _GeneratorBlueprintMixin, _GeneratorContextMixin, _GeneratorRegenMixin, _GeneratorNormalizerMixin,
    _GeneratorCopilotPromptMixin, _GeneratorCopilotMixin,
):
    """Multimodal question generator composing modular runtime, blueprint, normalizer & copilot mixins."""
    pass
