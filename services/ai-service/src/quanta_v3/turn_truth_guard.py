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

_ZERO_TOOL_DONE_RE = re.compile(
    r"(?<!chưa\s)(?<!không\s)(?<!chẳng\s)"
    r"\b(?:em|mình|quanta|hệ\s*thống)?\s*(?:đã|vừa|mới)\s+"
    r"(?:thả\s+(?:tim|cảm\s+xúc|like)|like|thích|bỏ\s+thích|"
    r"gửi|nhắn|đăng|tạo|sinh|xóa|xoá|sửa|cập\s+nhật|giao|ghim|bỏ\s+ghim|"
    r"lưu|xuất|bấm|nhấn|kích\s+hoạt|mở(?:\s+(?:kênh|trang|liên\s+kết|tab|hộp\s+thoại))?|"
    r"chuyển|tắt|bật|bình\s+luận|chia\s+sẻ|"
    r"thực\s+hiện(?:\s+(?:thao\s+tác|bấm|nhấn|lệnh|yêu\s+cầu|việc))?|"
    r"tiến\s+hành|hoàn\s+thành|xử\s+lý\s+xong|xác\s+nhận\s+hoàn\s+tất|"
    r"hoàn\s+tất\s+việc)\b",
    re.IGNORECASE,
)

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

_NEGATED_DONE_CONTEXT_RE = re.compile(
    r"(?:chưa\s+(?:thể|thực\s+hiện|tạo|gửi|đăng|xóa|xuất|mở|like)|"
    r"không\s+(?:thể|được|hỗ\s+trợ|có\s+quyền|tự\s+động)|"
    r"nếu\s+(?:anh|chị|thầy|cô|bạn)|để\s+em|sẽ\s+|muốn\s+em|"
    r"em\s+đã\s+(?:hiểu|nhận\s+được|nghe|ghi\s+nhớ\s+ý))",
    re.IGNORECASE,
)

_CALL_INTENT_RE = re.compile(
    r"\b(?:gọi(?:\s+(?:điện|video|thoại|huddle|nhóm|cho|đi|ngay))?|huddle|đàm\s*thoại|call)\b",
    re.IGNORECASE,
)
_EXPLICIT_MESSAGE_INTENT_RE = re.compile(
    r"\b(?:nhắn(?:\s*tin)?|gửi\s*(?:tin|lời\s*nhắn|đề|file|tệp|thông\s*báo)|thông\s*báo|chat\s+cho)\b",
    re.IGNORECASE,
)
_NEGATED_MESSAGE_RE = re.compile(
    r"(?:chứ|chư|không|ko|k)\s+(?:phải\s+)?(?:nhắn(?:\s*tin)?|gửi\s*tin)",
    re.IGNORECASE,
)

_COMPOUND_CONNECTOR_RE = re.compile(r"\b(?:và|với|cùng|rồi|kèm)\b", re.IGNORECASE)

# Bản đồ mục tiêu liên kết/màn hình tổng quát để phát hiện lệnh gộp bị thực thi thiếu (E2)
_KNOWN_LINK_TARGETS: Tuple[Tuple[str, Tuple[str, ...], Tuple[str, ...]], ...] = (
    ("YouTube", (r"\bytb\b", r"\byoutube\b"), ("youtube",)),
    ("Facebook", (r"\bfb\b", r"\bfacebook\b"), ("facebook",)),
    ("TikTok", (r"\btiktok\b",), ("tiktok",)),
    ("Diễn đàn", (r"\bdiễn\s*đàn\b", r"\bforum\b"), ("forum", "diễn đàn")),
    ("Q-Group", (r"\bq[- ]?group\b",), ("qgroup", "q-group")),
    ("Ngân hàng Đề", (r"\bngân\s*hàng\s*đề\b",), ("bank", "ngân hàng đề")),
    ("Trung tâm Hỗ trợ", (r"\bhỗ\s*trợ\b", r"\bsupport\b"), ("support", "hỗ trợ")),
)

_SELF_DENIAL_REPLY_RE = re.compile(
    r"(?:ở\s+(?:luồng|giao\s*diện)\s+(?:tra\s*cứu|chat\s*này)[^.\n]{0,80}(?:chỉ|không)|"
    r"không\s+(?:trực\s*tiếp\s*)?(?:thực\s*hiện|tự\s*động\s*bấm|gửi\s*thông\s*báo|giao\s*đề)[^.\n]{0,40}được)",
    re.IGNORECASE,
)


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


def has_ungrounded_completion_claim(reply: str) -> bool:
    """True nếu lời thoại khẳng định đã thực hiện hành động ghi/UI (bỏ qua câu phủ định/gợi ý)."""
    txt = (reply or "").strip()
    if not txt:
        return False
    for m in _ZERO_TOOL_DONE_RE.finditer(txt):
        start = max(0, m.start() - 28)
        end = min(len(txt), m.end() + 40)
        window = txt[start:end]
        if _NEGATED_DONE_CONTEXT_RE.search(txt[max(0, m.start() - 20) : m.start()]):
            continue
        if re.search(r"^\s*(?:chưa|không)\b", window[m.start() - start :], re.IGNORECASE):
            continue
        return True
    return False


def is_capability_self_denial(reply: str) -> bool:
    """True nếu câu trả lời tự phủ nhận khả năng thao tác mà Quanta thực tế có hỗ trợ."""
    return bool(_SELF_DENIAL_REPLY_RE.search(reply or ""))


def enforce_zero_tool_truth_guard(
    reply: str,
    actions: List[Dict[str, Any]],
    executed_tools_ok: Optional[int] = None,
    flags: Optional[List[str]] = None,
) -> str:
    """
    A1 + Đợt 11:
    - Luôn xóa sạch badge tick xanh xác nhận giao diện giả do LLM tự sinh (kể cả khi có tool chạy).
    - Khi lượt chạy không có action nào VÀ không có tool nào chạy thành công (`executed_tools_ok == 0`
      hoặc không truyền), chặn mọi câu khẳng định đã thực hiện hành động ghi/UI.
    """
    txt = (reply or "").strip()
    if not txt:
        return txt
    txt, badge_stripped = strip_forged_ui_confirm_badge(txt)
    if badge_stripped and isinstance(flags, list) and "forged_ui_badge_stripped" not in flags:
        flags.append("forged_ui_badge_stripped")
    has_actions = bool(actions)
    has_ok_tool = executed_tools_ok is not None and int(executed_tools_ok) > 0
    if has_actions or has_ok_tool:
        return txt
    if badge_stripped or has_ungrounded_completion_claim(txt):
        if isinstance(flags, list) and "verifier_sanitized" not in flags:
            flags.append("verifier_sanitized")
        return (
            "Dạ em chưa thực hiện thao tác đó trên hệ thống ạ. "
            "Thầy/Cô vui lòng nhắn rõ lại yêu cầu (kèm tên bài viết, nhóm hoặc đối tượng cụ thể nếu cần) "
            "để em chạy lệnh thực thi ngay giúp Thầy/Cô nhé!"
        )
    return txt


def is_call_or_huddle_intent(user_message: str) -> bool:
    """C1: True khi ý định chính là gọi điện/Huddle/đàm thoại chứ không phải nhắn tin văn bản."""
    msg = (user_message or "").strip()
    if not msg:
        return False
    if not _CALL_INTENT_RE.search(msg):
        return False
    # Cho qua nếu người dùng nói rõ "chứ không phải nhắn tin" (vẫn là ý định gọi!)
    cleaned = _NEGATED_MESSAGE_RE.sub(" ", msg)
    if _EXPLICIT_MESSAGE_INTENT_RE.search(cleaned):
        return False
    return True


def check_call_intent_blocks_send_message(
    tool_name: str,
    args: Dict[str, Any],
    user_message: str,
) -> Optional[Dict[str, Any]]:
    """C1: Chặn tuyệt đối `qgroup.sendMessage` khi ý định là gọi/Huddle (cấm gửi tin thay thế)."""
    if (tool_name or "").strip() != "qgroup.sendMessage":
        return None
    if not is_call_or_huddle_intent(user_message):
        return None
    # Cho phép nếu người dùng đang chia sẻ bài viết/đính kèm đề thi rõ ràng
    if isinstance(args, dict) and (args.get("examId") or args.get("sharedPost") or args.get("attachment")):
        return None
    return {
        "ok": False,
        "id": "",
        "items": [],
        "url": "",
        "error": "USE_HUDDLE_UI_NOT_MESSAGE",
        "hint": (
            "Thầy/Cô đang yêu cầu gọi điện/Huddle chứ không phải gửi tin nhắn văn bản. "
            "Hệ thống không gửi tin nhắn thay thế; hãy mở phòng trò chuyện tương ứng rồi bấm nút bắt đầu đàm thoại Huddle trên giao diện ạ."
        ),
    }


def sanitize_call_clarify_question(question: str, user_message: str) -> str:
    """C2: Khi người dùng muốn gọi/Huddle, lời hỏi lại không được gợi ý thành 'gọi/nhắn'."""
    q = (question or "").strip()
    if not q or not is_call_or_huddle_intent(user_message):
        return q
    q = re.sub(r"\bgọi\s*/\s*nhắn\b", "gọi", q, flags=re.IGNORECASE)
    q = re.sub(r"\bnhắn\s*/\s*gọi\b", "gọi", q, flags=re.IGNORECASE)
    return q


def _extract_compound_targets(user_message: str) -> List[Tuple[str, Tuple[str, ...]]]:
    msg = (user_message or "").strip()
    if not msg or not _COMPOUND_CONNECTOR_RE.search(msg):
        return []
    found: List[Tuple[str, Tuple[str, ...]]] = []
    for label, patterns, match_tokens in _KNOWN_LINK_TARGETS:
        if any(re.search(pat, msg, re.IGNORECASE) for pat in patterns):
            found.append((label, match_tokens))
    return found if len(found) >= 2 else []


def check_multi_action_completeness(
    user_message: str,
    actions: List[Dict[str, Any]],
    reply: str,
) -> str:
    """
    E2: Với lệnh gộp nêu >= 2 mục tiêu rõ ràng (vd "mở ytb và fb"), kiểm tra `actions` có phủ đủ không.
    Nếu chỉ thực thi được một phần, nối cảnh báo trung thực nêu rõ phần chưa thực hiện.
    """
    txt = (reply or "").strip()
    if not txt or not actions:
        return txt
    targets = _extract_compound_targets(user_message)
    if len(targets) < 2:
        return txt

    action_blob = " ".join(
        str((a.get("data") or {}).get("targetName") or "")
        + " "
        + str((a.get("data") or {}).get("targetScreen") or "")
        + " "
        + str((a.get("data") or {}).get("intentSummary") or "")
        + " "
        + str(((a.get("data") or {}).get("payload") or {}).get("href") or "")
        for a in actions
        if isinstance(a, dict)
    ).lower()

    missing = [lbl for lbl, tokens in targets if not any(tok in action_blob for tok in tokens)]
    if not missing or len(missing) == len(targets):
        return txt
    if any(m.lower() in txt.lower() and ("chưa" in txt.lower() or "thiếu" in txt.lower()) for m in missing):
        return txt
    return (
        f"{txt}\n\nLưu ý: Em chưa thực hiện được phần mở **{', '.join(missing)}** trong yêu cầu gộp vừa rồi. "
        f"Thầy/Cô nhắn thêm tên mục cần mở để em thực thi tiếp nhé ạ."
    )
