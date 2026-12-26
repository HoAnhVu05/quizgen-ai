# -*- coding: utf-8 -*-
"""
Quanta v3.4 — Piggyback AI Judge (`piggyback_judge.py`):
- Tận dụng lịch sử hội thoại đã có sẵn trong prompt LLM (0 API call thêm, ~0ms độ trễ).
- Khi có lượt trợ lý trước đó, chèn chỉ dẫn ngắn để LLM tự xuất tag ẩn `[[PREV_EVAL: ...]]`
  CHỈ khi người dùng thể hiện phản hồi rõ ràng (hài lòng / không hài lòng) về lượt trước.
- Bắt buộc strip sạch 100% tag `[[PREV_EVAL: ...]]` (kể cả tag hỏng/truncated) trước khi trả lời user.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

_PREV_EVAL_RE = re.compile(r"\s*\[\[\s*PREV_EVAL\s*:\s*(.*?)\s*\]\]\s*", re.IGNORECASE | re.DOTALL)
_PREV_EVAL_UNCLOSED_RE = re.compile(r"\s*\[\[\s*PREV_EVAL\s*:.*$", re.IGNORECASE | re.DOTALL)


def has_recent_assistant_turn(safe_history: Optional[List[Dict[str, Any]]]) -> bool:
    if not isinstance(safe_history, list) or not safe_history:
        return False
    for msg in reversed(safe_history[-6:]):
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or msg.get("sender") or "").strip().lower()
        txt = str(msg.get("content") or msg.get("text") or "").strip()
        if role in ("assistant", "model", "ai", "bot") and txt:
            return True
    return False


def build_prev_eval_prompt_suffix(safe_history: Optional[List[Dict[str, Any]]]) -> str:
    if not has_recent_assistant_turn(safe_history):
        return ""
    return (
        '\n- (Ẩn, đánh giá ngầm lượt trước) CHỈ nếu câu hiện tại của Thầy/Cô phản hồi rõ ràng về kết quả lượt trợ lý trước '
        '(khen/chấp nhận hoặc chê/báo sai/nhắc làm lại), nối thêm ở cuối cùng: '
        '`[[PREV_EVAL: {"satisfied": false, "reason": "mô tả ngắn <= 12 từ"}]]` (hoặc `true`). '
        'Nếu người dùng chuyển chủ đề mới hoặc không rõ thái độ, BỎ QUA không xuất tag này.'
    )


def extract_and_strip_prev_eval(raw_reply: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    txt = raw_reply or ""
    if "PREV_EVAL" not in txt.upper():
        return txt.strip(), None

    parsed_result: Optional[Dict[str, Any]] = None
    match = _PREV_EVAL_RE.search(txt)
    if match:
        payload_raw = (match.group(1) or "").strip()
        try:
            obj = json.loads(payload_raw)
            if isinstance(obj, dict) and "satisfied" in obj:
                sat_raw = obj.get("satisfied")
                if isinstance(sat_raw, bool):
                    sat_val: Any = sat_raw
                elif str(sat_raw).strip().lower() in ("true", "yes", "1"):
                    sat_val = True
                elif str(sat_raw).strip().lower() in ("false", "no", "0"):
                    sat_val = False
                else:
                    sat_val = "unknown"
                reason = str(obj.get("reason") or "").strip()[:140]
                if sat_val in (True, False):
                    parsed_result = {"satisfied": sat_val, "reason": reason}
        except (json.JSONDecodeError, TypeError, ValueError):
            parsed_result = None

    cleaned = _PREV_EVAL_RE.sub("", txt)
    cleaned = _PREV_EVAL_UNCLOSED_RE.sub("", cleaned)
    return cleaned.strip(), parsed_result


def strip_prev_eval_tags_only(raw_text: str) -> str:
    txt = str(raw_text or "")
    if "PREV_EVAL" not in txt.upper():
        return txt.strip()
    return _PREV_EVAL_UNCLOSED_RE.sub("", _PREV_EVAL_RE.sub("", txt)).strip()
