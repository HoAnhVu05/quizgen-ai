# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Standalone LLM Runtime & Reply Verifier (`llm_runtime.py`):
- Cung cấp toàn bộ hàm thuần cho vòng lặp LLM, chuyển đổi Protobuf, nhận diện casual/nav,
  sanitization lịch sử hội thoại, và kiểm duyệt trung thực đầu ra (`verify_and_sanitize_reply`).
- Độc lập 100% với `copilot_agent.py`, chỉ tái sử dụng pool key/client từ `generator.py`.
"""

from __future__ import annotations

import inspect
import os
import re
import threading
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from google import genai
from google.genai import types

def _load_generator_helpers() -> Tuple[int, Any, Any, Any]:
    """Lazy-import helper functions from `generator.py` to avoid circular imports during ASGI startup."""
    try:
        from .. import generator as _g
    except (ImportError, ValueError):
        try:
            from src import generator as _g
        except ImportError:
            import generator as _g
    return (
        int(getattr(_g, "MAX_KEY_PROBES_PER_MODEL", 5)),
        getattr(_g, "_normalize_genai_contents"),
        getattr(_g, "get_genai_client_for_key"),
        getattr(_g, "key_fingerprint"),
    )

try:
    from .shared_runtime_store import (
        clear_all_model_cooldowns,
        get_congested_models,
        get_model_cooldown_reason,
        get_model_timeouts,
        get_promote_blacklist,
        get_quanta_model_ladder,
        get_ram_cooldown_map,
        is_model_in_cooldown,
        record_gemini_error_cooldown,
        resolve_configured_primary_model,
    )
    from .ui_whitelist import sanitize_ui_leaks
except ImportError:
    try:
        from src.quanta_v3.shared_runtime_store import (
            clear_all_model_cooldowns,
            get_congested_models,
            get_model_cooldown_reason,
            get_model_timeouts,
            get_promote_blacklist,
            get_quanta_model_ladder,
            get_ram_cooldown_map,
            is_model_in_cooldown,
            record_gemini_error_cooldown,
            resolve_configured_primary_model,
        )
        from src.quanta_v3.ui_whitelist import sanitize_ui_leaks
    except ImportError:
        from quanta_v3.shared_runtime_store import (
            clear_all_model_cooldowns,
            get_congested_models,
            get_model_cooldown_reason,
            get_model_timeouts,
            get_promote_blacklist,
            get_quanta_model_ladder,
            get_ram_cooldown_map,
            is_model_in_cooldown,
            record_gemini_error_cooldown,
        )
        from quanta_v3.ui_whitelist import sanitize_ui_leaks

_GENAI_CONFIG_LOCK = threading.Lock()
_MODEL_COOLDOWN_UNTIL: Dict[Tuple[str, str], float] = get_ram_cooldown_map()

_CONGESTED_PREVIEW_MODELS = get_congested_models()
_PROMOTE_BLACKLIST = get_promote_blacklist()

# Intent regexes removed (C6 Mục 10) — routing handled by ONNX Router & Gemini tool calling.


def clear_model_cooldowns() -> None:
    """Xóa bộ nhớ cooldown các model Gemini (RAM + Redis, dùng cho test hoặc làm mới pool)."""
    clear_all_model_cooldowns()


def _extract_suggestions(message: str, screen: str) -> List[str]:
    del message
    if screen == "support":
        return ["🎫 Tạo phiếu hỗ trợ kỹ thuật", "💳 Kiểm tra gói cước & hạn mức", "🎫 Xem ticket hỗ trợ của tôi"]
    if screen == "generate":
        return ["📊 Đề xuất ma trận Bloom 20 câu", "📖 Tóm tắt các chương giáo trình", "⚡ Sinh 5 câu hỏi mẫu"]
    if screen == "bank":
        return ["📄 Xuất đề thi Word (.docx)", "🔍 Tìm câu hỏi Vận dụng cao", "📋 Xem các đề thi đã lưu"]
    return ["📚 Liệt kê giáo trình hiện có", "⚡ Đề xuất ma trận đề thi", "💡 Giải thích câu hỏi này"]


def _proto_to_python(val: Any) -> Any:
    """Chuyển đệ quy protobuf MapComposite/RepeatedComposite thành dict/list Python thuần."""
    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if hasattr(val, "items") and callable(val.items):
        return {str(k): _proto_to_python(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)) or hasattr(val, "__iter__"):
        return [_proto_to_python(item) for item in val]
    return val


def _sanitize_for_proto(val: Any) -> Any:
    """Chuyển đệ quy datetime/Decimal/UUID/bytes thành primitive JSON an toàn cho Protobuf Struct."""
    from datetime import date, datetime
    from decimal import Decimal
    from uuid import UUID

    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return int(val) if val == val.to_integral_value() else float(val)
    if isinstance(val, UUID):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return bytes(val).decode("utf-8", errors="replace")
    if isinstance(val, dict):
        return {str(k): _sanitize_for_proto(v) for k, v in val.items()}
    if isinstance(val, (list, tuple, set)):
        return [_sanitize_for_proto(item) for item in val]
    return str(val)


def _extract_function_calls(response: Any) -> List[Any]:
    calls: List[Any] = []
    try:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return calls
        parts = getattr(candidates[0].content, "parts", None) or []
        for p in parts:
            fc = getattr(p, "function_call", None)
            if fc and getattr(fc, "name", None):
                calls.append(fc)
    except Exception:
        pass
    return calls


def _extract_text(response: Any) -> str:
    try:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return getattr(response, "text", "") or ""
        parts = getattr(candidates[0].content, "parts", None) or []
        texts = [getattr(p, "text", "") for p in parts if getattr(p, "text", None)]
        return "\n".join(texts).strip()
    except Exception:
        try:
            return (response.text or "").strip()
        except Exception:
            return ""


_HISTORY_UI_BADGE_RE = re.compile(
    r"(?:\r?\n)*[ \t]*>[ \t]*\*\*✓\s*(?:Đã xác nhận hoàn tất trên giao diện thực tế|Đã thực thi cấu hình & bấm kích hoạt)[^\n]*"
    r"|(?:\r?\n)*[ \t]*✓\s*(?:Đã xác nhận hoàn tất trên giao diện thực tế|Đã thực thi cấu hình & bấm kích hoạt)[^\n]*",
    re.IGNORECASE,
)


def _sanitize_agent_history(history: Optional[List[Dict[str, Any]]]) -> Optional[List[Dict[str, Any]]]:
    """Lọc bớt câu trả lời text-only giả lập hành động và dòng badge xác nhận Frontend khỏi lịch sử LLM."""
    if not history:
        return history
    cleaned: List[Dict[str, Any]] = []
    for item in history[-12:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = str(item.get("content") or "")
        if role != "user":
            if _HISTORY_UI_BADGE_RE.search(content):
                content = _HISTORY_UI_BADGE_RE.sub("", content).strip()
            cleaned.append({**item, "content": content})
        else:
            cleaned.append(item)
    return cleaned


def _accepts_kwarg(fn: Any, kwarg: str) -> bool:
    """Kiểm tra hàm/mock (kể cả `side_effect`) có nhận keyword arg `kwarg` hay `**kwargs` không để tránh phá mock test."""
    target = getattr(fn, "side_effect", None)
    check_fn = target if callable(target) else fn
    try:
        params = inspect.signature(check_fn).parameters
        return kwarg in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    except Exception:
        return True


def _generate_step_with_fallback(
    generator: Any,
    system_instruction: str,
    contents: List[Any],
    tools: Any,
    tool_mode: Optional[str] = None,
    token_tally: Optional[Dict[str, int]] = None,
    fast_json: bool = False,
    response_mime_type: Optional[str] = None,
    thinking_budget: Optional[int] = None,
    turn_deadline: Optional[float] = None,
    thinking_level: Optional[str] = None,
    model_role: Optional[str] = None,
) -> Any:
    """Gọi Gemini model qua `google.genai.Client` với multi-key/multi-model fallback và cooldown pool."""
    raw_primary = (
        getattr(generator, "model_name", None)
        or os.getenv("AI_MODEL", "").strip()
        or None
    )
    role_norm = (model_role or "").strip().lower() or None
    configured_base_ladder = get_quanta_model_ladder(primary_model=None, role=role_norm)
    if role_norm == "planner":
        primary_model = raw_primary if (raw_primary and "lite" not in raw_primary.lower() and raw_primary in configured_base_ladder) else None
    else:
        primary_model = raw_primary
    unique_cands = get_quanta_model_ladder(primary_model=primary_model, role=role_norm)
    configured_primary = (
        configured_base_ladder[0]
        if configured_base_ladder
        else (resolve_configured_primary_model() or (unique_cands[0] if unique_cands else ""))
    )
    congested_models = get_congested_models()
    promote_blacklist = get_promote_blacklist()
    timeouts = get_model_timeouts()

    if hasattr(generator, "acquire_key_ring"):
        keys, start_idx = generator.acquire_key_ring()
    else:
        keys = list(getattr(generator, "api_keys", []) or [""])
        start_idx = int(getattr(generator, "current_key_idx", 0) or 0) % max(1, len(keys))

    max_key_probes, norm_contents_fn, get_client_fn, fp_fn = _load_generator_helpers()
    norm_contents = norm_contents_fn(contents)
    if tools is None:
        tools_list: Optional[List[Any]] = None
    elif isinstance(tools, (list, tuple)):
        tools_list = list(tools) if tools else None
    else:
        tools_list = [tools]

    effective_mime = response_mime_type or ("application/json" if fast_json else None)
    max_probes = min(len(keys), max_key_probes)
    overall_deadline = float(turn_deadline) if turn_deadline is not None else (time.monotonic() + float(timeouts.get("quanta_overall_deadline", 50.0)))
    supports_thinking_level = bool(
        hasattr(types, "ThinkingConfig")
        and hasattr(types.ThinkingConfig, "model_fields")
        and "thinking_level" in (getattr(types.ThinkingConfig, "model_fields", None) or {})
    )
    last_err = None
    deadline_expired = False
    skipped_reasons: set[str] = set()

    for cand in unique_cands:
        if is_model_in_cooldown(cand, "*"):
            r_glob = get_model_cooldown_reason(cand, "*")
            skipped_reasons.add(r_glob or "rate_limit")
            continue
        remaining = overall_deadline - time.monotonic()
        if remaining <= 1.0:
            deadline_expired = True
            break

        req_timeout = (
            float(timeouts.get("quanta_congested", 18.0))
            if cand in congested_models
            else float(timeouts.get("quanta_default", 25.0))
        )
        if thinking_budget is not None and "2.5" in cand.lower() and "flash" in cand.lower() and "lite" not in cand.lower():
            cand_thinking_budget: Optional[int] = int(thinking_budget)
        elif fast_json and "2.5" in cand.lower() and "flash" in cand.lower() and "lite" not in cand.lower():
            cand_thinking_budget = 0
        else:
            cand_thinking_budget = None

        probes_made = 0
        for offset in range(len(keys)):
            remaining = overall_deadline - time.monotonic()
            if remaining <= 1.0:
                deadline_expired = True
                break
            if is_model_in_cooldown(cand, "*"):
                break
            if probes_made >= max_probes:
                break

            key_slot = (start_idx + offset) % len(keys)
            active_key = keys[key_slot]
            fp = fp_fn(active_key) if active_key else f"slot-{key_slot}"
            if is_model_in_cooldown(cand, fp):
                r_key = get_model_cooldown_reason(cand, fp)
                skipped_reasons.add(r_key or "rate_limit")
                if not hasattr(generator, "acquire_key_ring") and hasattr(generator, "_rotate_key"):
                    generator._rotate_key()
                continue

            probes_made += 1
            http_opts = types.HttpOptions(timeout=max(2000, int(round(min(req_timeout, remaining) * 1000))))
            active_mode = tool_mode
            cand_thinking_level = str(thinking_level).strip() if (thinking_level and supports_thinking_level and "2.5" not in cand.lower()) else None
            allow_thinking_cfg = (cand_thinking_budget is not None) or (cand_thinking_level is not None)
            abort_model_on_server = False
            server_retries = 0
            for _mode_try in range(5):
                try:
                    cfg_kwargs: Dict[str, Any] = {
                        "system_instruction": system_instruction,
                        "http_options": http_opts,
                    }
                    if tools_list is not None:
                        cfg_kwargs["tools"] = tools_list
                        if active_mode:
                            cfg_kwargs["tool_config"] = types.ToolConfig(
                                function_calling_config=types.FunctionCallingConfig(mode=active_mode)
                            )
                    if effective_mime:
                        cfg_kwargs["response_mime_type"] = effective_mime
                    if allow_thinking_cfg:
                        tc_kwargs: Dict[str, Any] = {}
                        if cand_thinking_budget is not None:
                            tc_kwargs["thinking_budget"] = cand_thinking_budget
                        if cand_thinking_level is not None:
                            tc_kwargs["thinking_level"] = cand_thinking_level
                        if tc_kwargs:
                            cfg_kwargs["thinking_config"] = types.ThinkingConfig(**tc_kwargs)

                    gen_cfg = types.GenerateContentConfig(**cfg_kwargs)
                    client = get_client_fn(active_key) if active_key else None
                    if client is None:
                        fallback_c = getattr(generator, "model", None)
                        client = fallback_c if hasattr(fallback_c, "models") else None
                    if client is None:
                        client = genai.Client(api_key=active_key) if active_key else genai.Client()

                    res = client.models.generate_content(
                        model=cand,
                        contents=norm_contents,
                        config=gen_cfg,
                    )
                    if role_norm != "narrator" and "lite" not in cand.lower() and cand not in promote_blacklist:
                        generator.model_name = cand
                    if token_tally is not None:
                        u = getattr(res, "usage_metadata", None)
                        if u is not None:
                            token_tally["prompt"] = token_tally.get("prompt", 0) + int(getattr(u, "prompt_token_count", 0) or 0)
                            token_tally["completion"] = token_tally.get("completion", 0) + int(getattr(u, "candidates_token_count", 0) or 0)
                        primary_cand = configured_primary or (unique_cands[0] if unique_cands else cand)
                        token_tally.setdefault("primaryModel", primary_cand)
                        token_tally["actualModel"] = cand
                        if primary_cand and cand != primary_cand:
                            token_tally["fallbackModel"] = True
                        used = list(token_tally.get("modelsUsed") or [])
                        if cand not in used:
                            used.append(cand)
                        token_tally["modelsUsed"] = used
                    return res
                except Exception as exc:
                    last_err = exc
                    err_l = str(exc).lower()
                    is_invalid_arg = "invalid_argument" in err_l or "invalid argument" in err_l
                    if allow_thinking_cfg and (is_invalid_arg or any(x in err_l for x in ("thinking", "thinking_config", "thinking_budget", "thinking_level"))) and _mode_try < 2:
                        allow_thinking_cfg = False
                        continue
                    if active_mode and (is_invalid_arg or "tool_config" in err_l) and _mode_try < 2:
                        active_mode = "AUTO" if str(active_mode).upper() == "ANY" else None
                        continue
                    is_transient_srv = any(x in err_l for x in ("503", "502", "500", "unavailable"))
                    if is_transient_srv and server_retries < 2:
                        backoff_s = 2.0 if server_retries == 0 else 4.0
                        rem_now = overall_deadline - time.monotonic()
                        if rem_now > backoff_s + 2.0:
                            server_retries += 1
                            time.sleep(backoff_s)
                            rem_after = overall_deadline - time.monotonic()
                            http_opts = types.HttpOptions(timeout=max(2000, int(round(min(req_timeout, rem_after) * 1000))))
                            continue
                    err_kind = record_gemini_error_cooldown(cand, fp, exc)
                    if err_kind == "server_error" or (err_kind == "not_found" and (not fp or fp == "*")):
                        abort_model_on_server = True
                    if not hasattr(generator, "acquire_key_ring") and hasattr(generator, "_rotate_key"):
                        generator._rotate_key()
                    break
            if abort_model_on_server:
                break

    if last_err:
        raise last_err
    if deadline_expired:
        raise TimeoutError("TURN_DEADLINE_EXCEEDED: Yêu cầu xử lý vượt quá thời gian cho phép.")
    if "rate_limit" not in skipped_reasons and ("server_error" in skipped_reasons or "not_found" in skipped_reasons):
        raise RuntimeError("GEMINI_SERVICE_UNAVAILABLE: Dịch vụ AI Gemini đang tạm thời quá tải (503/504). Thầy/Cô vui lòng thử lại sau ít giây ạ.")
    raise RuntimeError("RATE_LIMIT_COOLDOWN: Các mô hình Gemini tạm thời đang trong thời gian chờ hồi hạn mức.")


def verify_and_sanitize_reply(
    reply: str,
    actions: List[Dict[str, Any]],
    user_message: str,
    executed_tools_ok: Optional[int] = None,
    verifier_flags: Optional[List[str]] = None,
) -> str:
    """
    Kiểm duyệt trung thực đầu ra cho Quanta v3.0:
    Chặn ảo giác xuất file / link tải giả / gửi email / gửi ticket khi `autoSubmit=False`,
    chặn rò rỉ CoT/debug lỗi và làm sạch toàn bộ UI token qua `sanitize_ui_leaks`.
    """
    clean_reply = reply.strip() if reply else ""
    clean_reply = re.sub(
        r"^[ \t]*(?:\[(?:Hệ thống đã phát|Lưu ý hệ thống)[^\]]*\]|\(Ghi chú ngữ cảnh nội bộ[^)]*\))[ \t]*\r?\n?",
        "",
        clean_reply,
        flags=re.IGNORECASE | re.MULTILINE,
    ).strip()
    valid_export_urls = {
        str((a.get("data") or {}).get("downloadUrl") or "").strip()
        for a in actions
        if isinstance(a, dict) and a.get("type") == "export_docx" and (a.get("data") or {}).get("downloadUrl")
    }
    has_export_action = bool(valid_export_urls)
    has_ui_or_nav_action = any(
        isinstance(a, dict) and a.get("type") in ("virtual_hands", "navigate")
        for a in actions
    )

    raw_json_action_block_re = re.compile(
        r"```(?:(?:json)?\s*[\[\{][^`]*?(?:\"?actionType\"?\s*:\s*\"[^\"]+\"|\"?targetScreen\"?\s*:\s*\"[^\"]+\")|"
        r"action:(?:export_docx|virtual_hands|DISPLAY_METRIC_CARD|metric_card|workflow_live|WORKFLOW_STEP|navigate))[^`]*?```",
        re.IGNORECASE | re.DOTALL,
    )
    if raw_json_action_block_re.search(clean_reply):
        clean_reply = raw_json_action_block_re.sub("", clean_reply).strip()
        if not clean_reply:
            clean_reply = (
                "Dạ hệ thống chưa kích hoạt được Bàn tay ảo cho thao tác vừa rồi nên em không thực hiện ngầm được. "
                "Thầy/Cô vui lòng nhắc lại ngắn gọn yêu cầu để em chạy lại ngay ạ."
            )

    found_export_urls = re.findall(r"(?:https?://[^\s\)\]\">']+)?/api/v1/ai/chat/exports/[^\s\)\]\">']+", clean_reply)
    invalid_export_urls = [
        u for u in found_export_urls
        if re.sub(r"^https?://[^/]+", "", u) not in valid_export_urls and u not in valid_export_urls
    ]
    if invalid_export_urls:
        for bad_url in set(invalid_export_urls):
            clean_reply = re.sub(
                rf"(?:📥\s*)?\[[^\]]*\]\(\s*{re.escape(bad_url)}\s*\)",
                "(tải trực tiếp trên thanh công cụ Bước 4)",
                clean_reply,
            ).replace(bad_url, "")
        clean_reply = re.sub(
            r"Thầy(?:/Cô)?\s+có\s+thể\s+bấm\s+vào\s+liên\s+kết\s+dưới\s+đây[^:\n]*:\s*",
            "File sẽ được tải trực tiếp từ thanh công cụ Bước 4 (Ngân hàng Đề) cho Thầy: ",
            clean_reply,
            flags=re.IGNORECASE,
        ).strip()

    # 3) Remove intent-guessing regexes & Vietnamese post-narrator rewrites (C6 Mục 10)
    # Only structural/security/protocol sanitizers stay below.

    cot_markers = (
        r"INTERNAL_ERROR", r"Tool\s*execution\s*failed", r"Mã\s*lỗi\s*:", r"Thông\s*báo\s*lỗi\s*:",
        r"Traceback\s*\(most\s*recent", r"Thought\s*:", r"In\s*this\s*case\s*,\s*I\s*will",
    )
    if any(re.search(p, clean_reply, re.IGNORECASE) for p in cot_markers):
        clean_reply = (
            "Dạ thưa Thầy/Cô, yêu cầu này hiện chưa thể thực hiện được hoặc đang gián đoạn xử lý. "
            "Thầy/Cô vui lòng cung cấp thêm thông tin chi tiết để Quanta hỗ trợ chính xác nhé ạ!"
        )

    clean_reply = re.sub(r"\[QUANTA_INCIDENT_RECOVERY\]\s*", "", clean_reply, flags=re.IGNORECASE).strip()
    clean_reply, _ = sanitize_ui_leaks(clean_reply)
    try:
        from .turn_truth_guard import enforce_zero_tool_truth_guard
    except ImportError:
        from src.quanta_v3.turn_truth_guard import enforce_zero_tool_truth_guard
    return enforce_zero_tool_truth_guard(clean_reply, actions, executed_tools_ok=executed_tools_ok, flags=verifier_flags)
