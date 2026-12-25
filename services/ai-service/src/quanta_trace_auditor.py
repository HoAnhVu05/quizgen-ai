# -*- coding: utf-8 -*-
"""
Quanta AI Advanced Trace Auditor (`quanta_trace_auditor.py`) — Nhóm F1/F2:
Phát hiện các lỗi hành vi thật mà bộ chấm điểm cũ bỏ sót (24/25 PASS mù):
- F1.1: Câu trả lời khẳng định "đã làm" trong khi 0 tool và 0 action.
- F1.2: Vòng lặp `disambiguation_choices` lặp >= 2 lượt liên tiếp.
- F1.3: Ý định gọi điện/Huddle nhưng lại gọi `qgroup.sendMessage`.
- F1.4: `react_readonly` từ chối khi người dùng nhắc lại yêu cầu ("kêu ... mà").
- F1.5: Rơi sang model dự phòng (`fallback_model`).
- F2: Tin nhắn người dùng thể hiện bực bội/sửa sai ("vãi, k dc luôn", "chứ k phải nhắn tin") -> hạ điểm lượt trước.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from .quanta_v3.turn_truth_guard import has_ungrounded_completion_claim, is_call_or_huddle_intent
except ImportError:
    from src.quanta_v3.turn_truth_guard import has_ungrounded_completion_claim, is_call_or_huddle_intent

_INSIST_REMINDER_RE = re.compile(
    r"(?:\b(?:kêu|bảo|nói|nhắn)\b[^.\n]{1,60}\bmà\b|\bnhắc\s+lại\b|\bđã\s+bảo\b|\blàm\s+lại\b)",
    re.IGNORECASE,
)

_READONLY_REFUSAL_RE = re.compile(
    r"(?:luồng\s+(?:chỉ\s+đọc|tra\s*cứu)|không\s+trực\s*tiếp\s+thực\s*hiện|"
    r"chỉ\s+hỗ\s*trợ\s+tra\s*cứu|không\s+tự\s+động\s+bấm\s+nút)",
    re.IGNORECASE,
)

_FRUSTRATION_OR_CORRECTION_RE = re.compile(
    r"(?:\b(?:vãi|vl|vcl|đéo|éo|k\s*dc|ko\s*dc|ko\s*được|k\s*được|chẳng\s*được|không\s*được\s*luôn)\b|"
    r"\b(?:chứ|chư)\s+(?:k|ko|không)\s+(?:phải|bảo|kêu)\b|"
    r"\b(?:kêu|bảo)\b[^.\n]{1,40}\bmà\b|"
    r"\bsai\s+ý\b|\bkhông\s+phải\s+(?:nhắn|gửi\s*tin|ý\s+đó)\b)",
    re.IGNORECASE,
)


def is_implicit_frustration_or_correction(query: str) -> bool:
    """F2: Nhận diện phản hồi bực bội/đính chính tự nhiên tiếng Việt ở lượt sau."""
    return bool(_FRUSTRATION_OR_CORRECTION_RE.search((query or "").strip()))


def audit_turn_advanced_signals(
    user_query: str,
    reply_text: str,
    routing: Optional[Dict[str, Any]] = None,
    telemetry: Optional[Dict[str, Any]] = None,
    usage: Optional[Dict[str, Any]] = None,
    prev_trace: Optional[Dict[str, Any]] = None,
) -> Tuple[int, str, List[str]]:
    """
    Trả về `(score_delta, fail_category_override, notes)` cho các tín hiệu F1.
    `score_delta` luôn <= 0.
    """
    r = routing or {}
    t = telemetry or {}
    u = usage or {}
    called = [c for c in (t.get("calledTools") or []) if isinstance(c, dict)]
    called_names = [str(c.get("name") or "") for c in called]
    action_types = [str(a) for a in (t.get("actionTypes") or []) if a]
    verifier_flags = [str(f) for f in (t.get("verifierFlags") or []) if f]
    v3_path = str(r.get("v3Path") or "")
    model_name = str(u.get("model") or t.get("modelName") or "").strip().lower()

    penalty = 0
    fail_cat = ""
    notes: List[str] = []

    # F1.1: 0 tool + 0 action nhưng lời thoại khẳng định "đã làm"
    if not called and not action_types and has_ungrounded_completion_claim(reply_text):
        penalty -= 50
        fail_cat = fail_cat or "verifier_sanitized"
        notes.append("Ảo giác hoàn tất: khẳng định đã thực hiện hành động nhưng không có tool/action nào chạy")

    # F1.2: Vòng lặp disambiguation_choices >= 2 lượt liên tiếp
    prev_actions = [str(a) for a in ((prev_trace or {}).get("actionTypes") or (prev_trace or {}).get("action_types") or []) if a]
    if "disambiguation_choices" in action_types and "disambiguation_choices" in prev_actions:
        penalty -= 45
        fail_cat = fail_cat or "routing_miss"
        notes.append("Kẹt vòng lặp hỏi làm rõ (disambiguation_choices lặp >= 2 lượt liên tiếp)")

    # F1.3: Ý định gọi điện/Huddle nhưng lại gọi qgroup.sendMessage
    if is_call_or_huddle_intent(user_query) and "qgroup.sendMessage" in called_names:
        penalty -= 50
        fail_cat = fail_cat or "tool_error"
        notes.append("Gọi nhầm công cụ ghi có hậu quả: gửi tin nhắn thật khi người dùng yêu cầu gọi điện/Huddle")

    # F1.4: react_readonly từ chối khi người dùng nhắc lại yêu cầu ("kêu ... mà")
    is_refusal = (v3_path == "react_readonly" and bool(_READONLY_REFUSAL_RE.search(reply_text or ""))) or bool(
        not called_names and _READONLY_REFUSAL_RE.search(reply_text or "")
    )
    if is_refusal and (_INSIST_REMINDER_RE.search(user_query or "") or is_implicit_frustration_or_correction(user_query)):
        penalty -= 45
        fail_cat = fail_cat or "routing_miss"
        notes.append("Rơi sai vào luồng chỉ đọc và từ chối khi người dùng nhắc lại/phàn nàn thao tác")

    # F1.5: Rơi sang model dự phòng (fallback_model)
    is_fallback = (
        bool(t.get("fallbackModel"))
        or ("fallback_model" in verifier_flags)
        or (
            bool(t.get("primaryModel"))
            and bool(model_name)
            and model_name != str(t.get("primaryModel") or "").strip().lower()
        )
        or (not t.get("primaryModel") and model_name.startswith("gemini-2.5"))
    )
    if is_fallback:
        penalty -= 20
        notes.append(f"Cảnh báo fallback_model: lượt này chạy bằng model dự phòng ({model_name or 'unknown'})")

    return penalty, fail_cat, notes
