# -*- coding: utf-8 -*-
"""
Quanta v3.2 — Shared Sync Runtime Store (`shared_runtime_store.py`):
- Sync Redis client (`redis.from_url`, fast 0.5s timeouts, 30s negative backoff,
  `QUANTA_DISABLE_REDIS=1` support) with thread-safe RAM fallback using `time.time()`.
- Shared Gemini model/key cooldown store (`EX` TTL in Redis + wall-clock RAM fallback)
  unifying `llm_runtime.py` and `generator.py`.
- Generic TTL JSON cache (`get_cached_json` / `set_cached_json` / `delete_cached_key`).
- Externalized `src/config/quanta_models.json` loader (`mtime`-cached with safe defaults).
"""

from __future__ import annotations

import copy
import json
import math
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import redis  # type: ignore
except ImportError:
    redis = None  # type: ignore

_STORE_LOCK = threading.Lock()
_COOLDOWN_PREFIX = "quanta:v3:model_cooldown:"
_REDIS_NEGATIVE_BACKOFF_SEC = 30.0
_REDIS_SOCKET_TIMEOUT_SEC = 0.5

_redis_client: Optional[Any] = None
_last_redis_failure_ts: float = 0.0

_RAM_COOLDOWNS: Dict[Tuple[str, str], float] = {}
_RAM_COOLDOWN_REASONS: Dict[Tuple[str, str], str] = {}
_RAM_JSON_CACHE: Dict[str, Tuple[str, float]] = {}

_DEFAULT_MODELS_CONFIG: Dict[str, Any] = {
    "default_model": "gemini-3-flash-preview",
    "congested_models": ["gemini-flash-latest", "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash"],
    "promote_blacklist": ["gemini-flash-latest", "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"],
    "timeouts_sec": {
        "quanta_default": 25.0,
        "quanta_congested": 18.0,
        "quanta_overall_deadline": 75.0,
        "generator_default": 45.0,
        "generator_congested": 15.0,
        "generator_overall_deadline": 65.0,
    },
    "quanta_candidates": [
        "gemini-3-flash-preview",
        "gemini-2.5-flash",
        "gemini-3.1-flash-lite-preview",
        "gemini-3.5-flash-lite",
        "gemini-flash-latest",
        "gemini-flash-lite-latest",
    ],
    "quanta_planner_candidates": [
        "gemini-3-flash-preview",
        "gemini-2.5-flash",
        "gemini-flash-latest",
    ],
    "quanta_narrator_candidates": [
        "gemini-3-flash-preview",
        "gemini-2.5-flash",
        "gemini-3.1-flash-lite-preview",
        "gemini-3.5-flash-lite",
        "gemini-flash-latest",
        "gemini-flash-lite-latest",
    ],
    "generator_model_map": {
        "gemini-3-flash-preview": [
            "gemini-3-flash-preview", "gemini-flash-latest", "gemini-2.5-flash",
            "gemini-3.5-flash-lite", "gemini-3.1-flash-lite-preview", "gemini-flash-lite-latest",
        ],
        "gemini-2.5-flash": [
            "gemini-2.5-flash", "gemini-3-flash-preview", "gemini-flash-latest",
            "gemini-3.5-flash-lite", "gemini-3.1-flash-lite-preview", "gemini-flash-lite-latest",
        ],
        "gemini-2.5-pro": ["gemini-2.5-pro", "gemini-1.5-pro", "gemini-3-flash-preview", "gemini-2.5-flash"],
        "gemini-1.5-pro": ["gemini-2.5-pro", "gemini-1.5-pro", "gemini-3-flash-preview", "gemini-2.5-flash"],
        "claude-3-5-sonnet": ["gemini-3-flash-preview", "gemini-2.5-pro", "gemini-2.5-flash"],
        "local-ollama": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite-preview", "gemini-2.5-flash"],
    },
    "generator_fallback_candidates": [
        "gemini-3-flash-preview", "gemini-2.5-flash", "gemini-flash-latest",
        "gemini-3.5-flash-lite", "gemini-3.1-flash-lite-preview", "gemini-flash-lite-latest",
        "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-2.5-pro",
    ],
}

_CONFIG_CACHE: Dict[str, Any] = {"path": "", "mtime": -1.0, "data": None}


def is_redis_disabled() -> bool:
    """True khi `QUANTA_DISABLE_REDIS` bật (1/true/yes/on) để offline unittest không chạm socket."""
    return os.getenv("QUANTA_DISABLE_REDIS", "").strip().lower() in ("1", "true", "yes", "on")


def _mark_redis_failure() -> None:
    global _redis_client, _last_redis_failure_ts
    with _STORE_LOCK:
        _redis_client = None
        _last_redis_failure_ts = time.time()


def _resolve_redis_url() -> str:
    url = os.getenv("REDIS_URL", "").strip()
    if url:
        return url
    host = os.getenv("REDIS_HOST", "localhost").strip() or "localhost"
    port = os.getenv("REDIS_PORT", "6379").strip() or "6379"
    return f"redis://{host}:{port}/0"


def get_redis_client() -> Optional[Any]:
    """Trả về sync Redis client (timeout 0.5s, negative backoff 30s) hoặc None khi offline/disabled."""
    global _redis_client, _last_redis_failure_ts
    if is_redis_disabled():
        return None
    with _STORE_LOCK:
        if _redis_client is not None:
            return _redis_client
        if _last_redis_failure_ts > 0.0 and (time.time() - _last_redis_failure_ts) < _REDIS_NEGATIVE_BACKOFF_SEC:
            return None
        if redis is None:
            _last_redis_failure_ts = time.time()
            return None
        try:
            client = redis.from_url(
                _resolve_redis_url(),
                password=os.getenv("REDIS_PASSWORD") or None,
                decode_responses=True,
                socket_connect_timeout=_REDIS_SOCKET_TIMEOUT_SEC,
                socket_timeout=_REDIS_SOCKET_TIMEOUT_SEC,
                retry_on_timeout=False,
            )
            client.ping()
            _redis_client = client
            return _redis_client
        except Exception:
            _redis_client = None
            _last_redis_failure_ts = time.time()
            return None


def reset_runtime_store_for_tests() -> None:
    """Làm sạch trạng thái Redis client, backoff, RAM cache và model config cache cho unit test."""
    global _redis_client, _last_redis_failure_ts
    with _STORE_LOCK:
        _redis_client = None
        _last_redis_failure_ts = 0.0
        _RAM_COOLDOWNS.clear()
        _RAM_COOLDOWN_REASONS.clear()
        _RAM_JSON_CACHE.clear()
        _CONFIG_CACHE["path"] = ""
        _CONFIG_CACHE["mtime"] = -1.0
        _CONFIG_CACHE["data"] = None


def get_ram_cooldown_map() -> Dict[Tuple[str, str], float]:
    """Dict RAM fallback cho cooldown (giữ tương thích với `_MODEL_COOLDOWN_UNTIL` / `_GEN_MODEL_COOLDOWN_UNTIL`)."""
    return _RAM_COOLDOWNS


def _cooldown_redis_key(model: str, key_fp: str) -> str:
    return f"{_COOLDOWN_PREFIX}{model}:{key_fp}"


def get_model_cooldown_until(model: str, key_fp: str = "*") -> float:
    """Lấy wall-clock epoch `time.time()` hết hạn cooldown của `(model, key_fp)`, hoặc 0.0."""
    now = time.time()
    redis_until = 0.0
    client = get_redis_client()
    if client is not None:
        try:
            raw = client.get(_cooldown_redis_key(model, key_fp))
            if raw is not None:
                val = float(raw)
                if val > now:
                    redis_until = val
        except Exception:
            _mark_redis_failure()

    with _STORE_LOCK:
        ram_until = float(_RAM_COOLDOWNS.get((model, key_fp), 0.0) or 0.0)
        if 0.0 < ram_until <= now:
            _RAM_COOLDOWNS.pop((model, key_fp), None)
            ram_until = 0.0

    best = max(redis_until, ram_until)
    return best if best > now else 0.0


def is_model_in_cooldown(model: str, key_fp: str = "*", now: Optional[float] = None) -> bool:
    """True nếu `(model, key_fp)` đang nằm trong thời gian chờ hồi hạn mức."""
    now_ts = float(now) if now is not None else time.time()
    return get_model_cooldown_until(model, key_fp) > now_ts


def _cooldown_reason_redis_key(model: str, key_fp: str) -> str:
    return f"{_COOLDOWN_PREFIX}reason:{model}:{key_fp}"


def get_model_cooldown_reason(model: str, key_fp: str = "*") -> str:
    """Lấy lý do cooldown (`'rate_limit'|'server_error'|'not_found'|''`) của `(model, key_fp)`."""
    with _STORE_LOCK:
        ram_reason = str(_RAM_COOLDOWN_REASONS.get((model, key_fp), "") or "")
    if ram_reason:
        return ram_reason
    client = get_redis_client()
    if client is not None:
        try:
            raw = client.get(_cooldown_reason_redis_key(model, key_fp))
            if raw is not None:
                return raw.decode("utf-8", errors="ignore") if isinstance(raw, (bytes, bytearray)) else str(raw)
        except Exception:
            _mark_redis_failure()
    return ""


def set_model_cooldown(model: str, key_fp: str, ttl_seconds: float, reason: str = "rate_limit") -> float:
    """Ghi nhận cooldown vào RAM (`time.time()`) và Redis (`EX` TTL). Trả về epoch hết hạn."""
    ttl = max(1.0, float(ttl_seconds))
    until_ts = time.time() + ttl
    clean_reason = str(reason or "rate_limit").strip() or "rate_limit"
    with _STORE_LOCK:
        _RAM_COOLDOWNS[(model, key_fp)] = until_ts
        _RAM_COOLDOWN_REASONS[(model, key_fp)] = clean_reason

    client = get_redis_client()
    if client is not None:
        try:
            ex_sec = max(1, math.ceil(ttl))
            client.set(_cooldown_redis_key(model, key_fp), f"{until_ts:.3f}", ex=ex_sec)
            client.set(_cooldown_reason_redis_key(model, key_fp), clean_reason, ex=ex_sec)
        except Exception:
            _mark_redis_failure()
    return until_ts


def clear_all_model_cooldowns() -> int:
    """Xóa toàn bộ cooldown trong RAM và trên Redis (theo prefix `quanta:v3:model_cooldown:*`)."""
    with _STORE_LOCK:
        cleared = len(_RAM_COOLDOWNS)
        _RAM_COOLDOWNS.clear()
        _RAM_COOLDOWN_REASONS.clear()

    client = get_redis_client()
    if client is not None:
        try:
            keys = list(client.scan_iter(match=f"{_COOLDOWN_PREFIX}*", count=200))
            if keys:
                deleted = client.delete(*keys)
                cleared = max(cleared, int(deleted or len(keys)))
        except Exception:
            _mark_redis_failure()
    return cleared


def record_gemini_error_cooldown(model: str, key_fp: str, exc: Exception) -> str:
    """Phân loại lỗi Gemini & đặt cooldown chuẩn; trả về `'rate_limit'|'auth_key_error'|'not_found'|'server_error'|'other'`."""
    err_l = str(exc).lower()
    exc_type_name = type(exc).__name__
    if any(x in err_l for x in ("429", "quota", "resource_exhausted")):
        is_per_min = any(x in err_l for x in ("perminute", "per_minute"))
        is_daily = (not is_per_min) and any(x in err_l for x in ("perday", "daily", "per_day", "limit: 20"))
        set_model_cooldown(model, key_fp, 600.0 if is_daily else 45.0, reason="rate_limit")
        return "rate_limit"
    if any(x in err_l for x in ("403", "api_key_invalid", "api key not valid", "permission_denied", "unauthenticated", "401")):
        scoped_fp = key_fp if (key_fp and key_fp != "*") else "*"
        set_model_cooldown(model, scoped_fp, 600.0, reason="auth_key_error")
        return "auth_key_error"
    if "not found" in err_l or "404" in err_l:
        scoped_fp = key_fp if (key_fp and key_fp != "*") else "*"
        set_model_cooldown(model, scoped_fp, 3600.0, reason="not_found")
        return "not_found"
    if (
        isinstance(exc, (TimeoutError, ConnectionError, OSError))
        or any(tok in exc_type_name for tok in ("Timeout", "RemoteProtocolError", "ConnectError", "ReadError", "NetworkError", "TransportError"))
        or any(x in err_l for x in ("500", "502", "503", "504", "timeout", "timed out", "deadline", "unavailable", "disconnected", "reset by peer"))
    ):
        set_model_cooldown(model, "*", 10.0, reason="server_error")
        return "server_error"
    return "other"


def get_cached_json(key: str) -> Optional[Any]:
    """Đọc JSON cache từ Redis (fail-open <0.5s sang RAM cache), không bao giờ raise."""
    client = get_redis_client()
    if client is not None:
        try:
            raw = client.get(key)
            if raw:
                return json.loads(raw)
        except Exception:
            _mark_redis_failure()

    now = time.time()
    with _STORE_LOCK:
        entry = _RAM_JSON_CACHE.get(key)
        if not entry:
            return None
        payload, exp = entry
        if exp > 0.0 and now > exp:
            _RAM_JSON_CACHE.pop(key, None)
            return None
    try:
        return json.loads(payload)
    except Exception:
        return None


def set_cached_json(key: str, value: Any, ttl_seconds: float = 30.0) -> bool:
    """Ghi JSON cache vào RAM và Redis (`EX` TTL), fail-open không raise."""
    try:
        payload = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return False

    ttl = max(1.0, float(ttl_seconds))
    with _STORE_LOCK:
        _RAM_JSON_CACHE[key] = (payload, time.time() + ttl)

    client = get_redis_client()
    if client is not None:
        try:
            client.set(key, payload, ex=max(1, math.ceil(ttl)))
        except Exception:
            _mark_redis_failure()
    return True


def delete_cached_key(key: str) -> None:
    """Xóa key cache khỏi RAM và Redis."""
    with _STORE_LOCK:
        _RAM_JSON_CACHE.pop(key, None)
    client = get_redis_client()
    if client is not None:
        try:
            client.delete(key)
        except Exception:
            _mark_redis_failure()


def resolve_models_config_path() -> Path:
    """Đường dẫn file `quanta_models.json` (hỗ trợ env override `QUANTA_MODELS_CONFIG_PATH`)."""
    override = os.getenv("QUANTA_MODELS_CONFIG_PATH", "").strip()
    if override:
        return Path(override)
    return Path(__file__).resolve().parent.parent / "config" / "quanta_models.json"


def load_quanta_models_config(force: bool = False) -> Dict[str, Any]:
    """Đọc `quanta_models.json` có cache theo `mtime`, luôn fallback về cấu hình mặc định an toàn."""
    path = resolve_models_config_path()
    path_str = str(path)
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = -1.0

    with _STORE_LOCK:
        if (
            not force
            and _CONFIG_CACHE["path"] == path_str
            and _CONFIG_CACHE["mtime"] == mtime
            and _CONFIG_CACHE["data"] is not None
        ):
            return copy.deepcopy(_CONFIG_CACHE["data"])

    merged = copy.deepcopy(_DEFAULT_MODELS_CONFIG)
    if mtime >= 0.0:
        try:
            with open(path, "r", encoding="utf-8") as f:
                parsed = json.load(f)
            if isinstance(parsed, dict):
                merged["_explicit_keys"] = sorted(str(k) for k, v in parsed.items() if v)
                for key in (
                    "default_model",
                    "congested_models",
                    "promote_blacklist",
                    "quanta_candidates",
                    "quanta_planner_candidates",
                    "quanta_narrator_candidates",
                    "generator_fallback_candidates",
                ):
                    if key in parsed and parsed[key]:
                        merged[key] = parsed[key]
                if isinstance(parsed.get("timeouts_sec"), dict):
                    merged["timeouts_sec"].update(parsed["timeouts_sec"])
                if isinstance(parsed.get("generator_model_map"), dict):
                    merged["generator_model_map"].update(parsed["generator_model_map"])
        except Exception:
            pass

    with _STORE_LOCK:
        _CONFIG_CACHE["path"] = path_str
        _CONFIG_CACHE["mtime"] = mtime
        _CONFIG_CACHE["data"] = copy.deepcopy(merged)
    return merged


def resolve_configured_primary_model() -> str:
    """Giải quyết primary model từ `system_master_config.default_ai_model` -> `AI_MODEL` -> `quanta_models.json.default_model`."""
    try:
        from .executors.common import fetch_system_master_config_sync
        scfg = fetch_system_master_config_sync({})
        if isinstance(scfg, dict):
            dm = str(scfg.get("default_ai_model") or "").strip()
            if dm:
                return dm
    except Exception:
        pass
    env_m = os.getenv("AI_MODEL", "").strip()
    if env_m:
        return env_m
    cfg = load_quanta_models_config()
    return str(cfg.get("default_model") or "gemini-3-flash-preview").strip()


def get_quanta_model_ladder(primary_model: Optional[str] = None, role: Optional[str] = None) -> List[str]:
    cfg = load_quanta_models_config()
    role_norm = (role or "").strip().lower()
    explicit_keys = set(cfg.get("_explicit_keys") or [])
    default_m = (
        str(cfg.get("default_model") or "").strip()
        if "default_model" in explicit_keys
        else resolve_configured_primary_model()
    ) or "gemini-3-flash-preview"
    if role_norm in ("planner", "narrator"):
        role_key = f"quanta_{role_norm}_candidates"
        if "quanta_candidates" in explicit_keys and role_key not in explicit_keys:
            candidates = cfg.get("quanta_candidates") or []
        else:
            candidates = cfg.get(role_key) or cfg.get("quanta_candidates") or []
    else:
        candidates = cfg.get("quanta_candidates") or []
    raw = [primary_model or default_m, *candidates]
    seen: Set[str] = set()
    return [m for m in raw if isinstance(m, str) and m.strip() and not (m in seen or seen.add(m))]


def get_congested_models() -> Set[str]:
    return {str(m).strip() for m in (load_quanta_models_config().get("congested_models") or []) if str(m).strip()}


def get_promote_blacklist() -> Set[str]:
    return {str(m).strip() for m in (load_quanta_models_config().get("promote_blacklist") or []) if str(m).strip()}


def get_generator_model_map() -> Dict[str, List[str]]:
    raw = load_quanta_models_config().get("generator_model_map") or {}
    return {str(k): [str(x) for x in v if str(x).strip()] for k, v in raw.items() if isinstance(v, list)}


def get_generator_fallback_models() -> List[str]:
    return [str(m).strip() for m in (load_quanta_models_config().get("generator_fallback_candidates") or []) if str(m).strip()]


def get_model_timeouts() -> Dict[str, float]:
    raw = load_quanta_models_config().get("timeouts_sec") or {}
    out: Dict[str, float] = {}
    for k, v in raw.items():
        try:
            out[str(k)] = float(v)
        except (TypeError, ValueError):
            pass
    return out
