# -*- coding: utf-8 -*-
"""
Quanta v3.5 — Turn Truth, Call-Intent & Multi-Action Guards (`turn_truth_guard.py`):
- Nhóm A1: Chặn ảo giác khẳng định "đã thực hiện" khi 0 tool / 0 action thành công.
- Nhóm A2: Prompt luồng `casual` cấm tự phủ nhận năng lực hệ thống và nhắc trung thực.
- Nhóm C1/C2: Chặn `qgroup.sendMessage` khi ý định là gọi điện/Huddle; làm sạch lời hỏi lại.
- Nhóm E2: Kiểm tra tính đầy đủ của lệnh gộp nhiều mục tiêu UI/điều hướng.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

# Intent-guessing regexes removed (C6 Mục 10). Only forged UI confirm badge stripping remains.

_FORGED_UI_BADGE_RE = re.compile(
    r"(?:\r?\n)*[ \t]*>[ \t]*\*\*✓\s*(?:Đã xác nhận hoàn tất trên giao diện thực tế|Đã thực thi cấu hình & bấm kích hoạt)[^\n]*"
    r"|(?:\r?\n)*[ \t]*✓\s*(?:Đã xác nhận hoàn tất trên giao diện thực tế|Đã thực thi cấu hình & bấm kích hoạt)[^\n]*",
    re.IGNORECASE,
)


def strip_forged_ui_confirm_badge(reply: str) -> Tuple[str, bool]:
    """Xóa sạch mọi dòng badge xác nhận giao diện thực tế do LLM tự sinh hoặc sao chép từ lịch sử."""
    txt = str(reply or "")
    if not txt or not _FORGED_UI_BADGE_RE.search(txt):
        return txt.strip(), False
    cleaned = _FORGED_UI_BADGE_RE.sub("", txt).strip()
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, True


def build_casual_system_prompt(
    user_name: str,
    time_line: str = "",
    working_memory: Optional[Dict[str, Any]] = None,
    safe_history: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Prompt luồng `casual` trung thực: cấm bịa đã làm xong, cấm tự phủ nhận năng lực, và thấy `lastWriteTurn` (3B.6)."""
    try:
        from .piggyback_judge import build_prev_eval_prompt_suffix
    except ImportError:
        from src.quanta_v3.piggyback_judge import build_prev_eval_prompt_suffix
    time_part = f"{time_line}\n" if time_line else ""
    mem_part = ""
    if isinstance(working_memory, dict) and working_memory:
        snippets: List[str] = []
        lw = working_memory.get("lastWriteTurn")
        if isinstance(lw, dict) and lw.get("tool"):
            bname = str(lw.get("bookName") or lw.get("targetName") or "").strip()
            qcnt = lw.get("questionCount")
            detail = " ".join(p for p in (f"tài liệu '{bname}'" if bname else "", f"({qcnt} câu)" if qcnt else "") if p)
            snippets.append(f"Thao tác gần nhất Quanta vừa thực hiện: {lw.get('tool')} {detail}".strip())
        ld = working_memory.get("lastDoc")
        if isinstance(ld, dict) and ld.get("name"):
            snippets.append(f"Giáo trình đang đề cập gần nhất: {ld.get('name')}")
        le = working_memory.get("lastExam")
        if isinstance(le, dict) and le.get("title"):
            snippets.append(f"Đề thi đang đề cập gần nhất: {le.get('title')}")
        if snippets:
            mem_part = "NGỮ CẢNH PHIÊN GẦN NHẤT (trả lời trung thực theo dữ liệu này, không chối bỏ việc vừa làm):\n- " + "\n- ".join(snippets) + "\n"
    return (
        f"Bạn là Quanta — Trợ lý thân thiện của QuizGen AI đang trò chuyện với {user_name}.\n"
        f"{time_part}{mem_part}"
        "Trả lời tự nhiên, ấm áp, ngắn gọn bằng tiếng Việt. "
        "Nếu được hỏi ngày/giờ/thứ/âm lịch/Tết hiện tại, hãy dựa chính xác vào dòng thời gian Việt Nam (GMT+7) ở trên.\n"
        "QUY TẮC TRUNG THỰC BẮT BUỘC:\n"
        "- Không bịa tính năng hệ thống và TUYỆT ĐỐI KHÔNG tự phủ nhận năng lực của Quanta "
        "(cấm nói 'em chỉ tra cứu', 'em không tự bấm nút/gửi thông báo/giao đề được').\n"
        "- Ở lượt trò chuyện này chưa có công cụ hệ thống nào chạy: nếu người dùng đang yêu cầu thao tác "
        "(như thả cảm xúc/like, gửi tin, đăng bài, giao đề, gọi Huddle, mở trang...), "
        "TUYỆT ĐỐI KHÔNG nói 'đã làm xong' hay 'đã thực hiện rồi'; hãy nói trung thực là em chưa thực hiện thao tác đó "
        "và mời Thầy/Cô nói rõ lại yêu cầu/đối tượng để em chạy lệnh ngay ạ."
        + build_prev_eval_prompt_suffix(safe_history)
    )


def enforce_zero_tool_truth_guard(
    reply: str,
    actions: List[Dict[str, Any]],
    executed_tools_ok: Optional[int] = None,
    flags: Optional[List[str]] = None,
) -> str:
    """Xóa sạch badge tick xanh xác nhận giao diện giả do LLM tự sinh (không dùng regex đoán ý định)."""
    del actions, executed_tools_ok
    txt = (reply or "").strip()
    if not txt:
        return txt
    txt, badge_stripped = strip_forged_ui_confirm_badge(txt)
    if badge_stripped and isinstance(flags, list) and "forged_ui_badge_stripped" not in flags:
        flags.append("forged_ui_badge_stripped")
    return txt
