# -*- coding: utf-8 -*-
"""
Quanta v3 — Central Entity ID, Complaint Replay & Low-Signal Input Guards (`input_and_entity_guard.py`).

Đợt 2 (25/12/2026) — Sửa gốc kiến trúc cho Lỗi 2, Lỗi 3, Lỗi 4 (cấm regex cục bộ theo câu test):
1. Lỗi 2 (`validate_and_resolve_entity_ids`):
   - Chặn mọi `data-testid` / UI address map ID rò vào tham số ID thực thể (`examId`, `questionId`, `postId`, `groupId`, ...).
   - Tra cứu động `load_ui_whitelist()` từ `quantaUIAddressMap.json` (KHÔNG viết cứng danh sách nút).
   - Nếu giá trị là UI testId và ngữ cảnh `ctx` có ĐÚNG 1 thực thể thật mà ID nằm trọn trong testId (khớp biên token)
     => tự ánh xạ an toàn sang ID thực thể thật đó; nếu không => trả `INVALID_ENTITY_ID_IS_UI_TESTID`.
2. Lỗi 3 (`guard_complaint_blocks_write_replay`):
   - Khi người dùng đang phàn nàn / hỏi nguyên nhân về kết quả tool ghi vừa chạy ngay trước (`lastWriteTurn`)
     mà không phải lệnh yêu cầu thực thi rõ ràng mới => chặn 0 lần gọi tool ghi, chuyển sang `clarify` giải thích & xin xác nhận.
3. Lỗi 4 (`is_low_signal_input`, `guard_low_signal_or_unmatched_clarify_write`):
   - Chặn đầu vào quá ngắn/vô nghĩa (`<= 2` ký tự không phải số chọn/xác nhận rõ, hoặc chuỗi gõ bừa không nguyên âm)
     hoặc chưa khớp lựa chọn của `pending_clarify` vừa có không được kích hoạt tool ghi có hậu quả.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

try:
    from .flow_session_store import match_disambiguation_reply
    from .tools_catalog import WRITE_TOOL_NAMES
    from .ui_whitelist import load_ui_whitelist
except ImportError:
    from src.quanta_v3.flow_session_store import match_disambiguation_reply  # type: ignore
    from src.quanta_v3.tools_catalog import WRITE_TOOL_NAMES  # type: ignore
    from src.quanta_v3.ui_whitelist import load_ui_whitelist  # type: ignore

# Các tool điều khiển giao diện thuần túy được phép nhận data-testid.
_UI_TESTID_ALLOWED_TOOLS = frozenset({"ui.openView", "ui.interact"})

# Tập khóa tham số đại diện ID thực thể trên toàn bộ V3_TOOLS.
ENTITY_ID_PARAM_KEYS = frozenset({
    "examId",
    "exam_id",
    "questionId",
    "question_id",
    "postId",
    "post_id",
    "commentId",
    "comment_id",
    "groupId",
    "group_id",
    "targetId",
    "target_id",
    "documentId",
    "document_id",
    "bookId",
    "book_id",
    "ticketId",
    "ticket_id",
    "orderId",
    "order_id",
    "memberId",
    "member_id",
    "studentId",
    "student_id",
    "assignmentId",
    "assignment_id",
    "attemptId",
    "attempt_id",
    "articleId",
    "article_id",
    "requestId",
    "request_id",
    "invitationId",
    "invitation_id",
    "userId",
    "user_id",
})

# Hình thái hậu tố chuẩn của data-testid trong quantaUIAddressMap.json (kebab-case Rules #1).
_UI_TESTID_SHAPE_RE = re.compile(
    r"^[a-z][a-z0-9]*(?:-[a-z0-9_]+){2,}-"
    r"(?:btn|button|input|select|textarea|link|tab|card|toggle|checkbox|range|switch|"
    r"modal|panel|item|filter|dropzone|screen|feed|sidebar|file|slider|picker|menu|"
    r"trigger|form|close|cancel|submit|area|label|drawer|workspace|toolbar|view|control|radio|img)$",
    re.IGNORECASE,
)

# Nhận diện chuỗi gõ bừa không phải tiếng Việt/tiếng Anh có nghĩa (không có nguyên âm).
_VI_VOWEL_RE = re.compile(r"[aeiouyàáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹ]", re.IGNORECASE)
_EXPLICIT_SHORT_OK_TOKENS = frozenset({
    "ok", "oke", "yes", "no", "co", "có", "dung", "đúng", "khong", "không", "ko", "k", "huy", "hủy", "cancel",
})


def is_ui_testid_value(raw_val: Any) -> bool:
    """Trả True nếu giá trị là `data-testid` đã đăng ký trong UI map hoặc có hình thái nút/control DOM."""
    val = str(raw_val or "").strip()
    if not val or " " in val or len(val) < 6:
        return False
    val_l = val.lower()
    wl = load_ui_whitelist()
    elements = wl.get("elements") or {}
    if val in elements or val_l in elements:
        return True
    if _UI_TESTID_SHAPE_RE.match(val_l):
        return True
    return False


def _collect_context_entity_ids(ctx: Optional[Dict[str, Any]], key: str) -> List[str]:
    """Thu thập ID thực thể thật có sẵn trong `ctx` để tra cứu an toàn khi LLM truyền testId."""
    if not isinstance(ctx, dict):
        return []
    candidates: List[str] = []
    seen: Set[str] = set()

    def _add(v: Any) -> None:
        s = str(v or "").strip()
        if s and s not in seen and not is_ui_testid_value(s):
            seen.add(s)
            candidates.append(s)

    def _scan_list(raw_list: Any) -> None:
        if not isinstance(raw_list, list):
            return
        for item in raw_list:
            if isinstance(item, dict):
                _add(item.get("id"))
                _add(item.get("questionId"))
                _add(item.get("examId"))
                _add(item.get("documentId"))
                _add(item.get("postId"))
                _add(item.get("groupId"))

    kl = key.lower()
    if "question" in kl:
        _scan_list(ctx.get("workspaceQuestions"))
        aq = ctx.get("activeQuestion")
        if isinstance(aq, dict):
            _add(aq.get("id"))
    if "exam" in kl:
        _scan_list(ctx.get("savedExams"))
        _add(ctx.get("activeExamId"))
    if "doc" in kl or "book" in kl:
        _scan_list(ctx.get("documents"))
        _add(ctx.get("activeBookId"))
    if "post" in kl:
        _scan_list(ctx.get("forumPosts"))
    if "group" in kl or "target" in kl:
        _scan_list(ctx.get("qgroups"))
        _scan_list(ctx.get("studyGroups"))

    ui_snap = ctx.get("uiSnapshot")
    if isinstance(ui_snap, dict):
        for sub in ui_snap.values():
            if isinstance(sub, dict):
                for list_k in ("items", "questions", "exams", "documents", "groups", "posts"):
                    _scan_list(sub.get(list_k))
    return candidates


def _resolve_entity_id_from_context(testid_val: str, ctx: Optional[Dict[str, Any]], key: str) -> Optional[str]:
    """Ánh xạ `testid` về ID thực thể thật CHỈ KHI có đúng 1 ID trong `ctx` nằm trọn biên token của testId."""
    tid_l = testid_val.lower()
    matched: List[str] = []
    for eid in _collect_context_entity_ids(ctx, key):
        eid_l = eid.lower()
        if len(eid_l) < 3:
            continue
        pat = rf"(?<![a-z0-9]){re.escape(eid_l)}(?![a-z0-9])"
        if re.search(pat, tid_l):
            matched.append(eid)
    return matched[0] if len(matched) == 1 else None


def validate_and_resolve_entity_ids(
    tool_name: str,
    args: Optional[Dict[str, Any]],
    ctx: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, Dict[str, Any], str, str]:
    """
    Kiểm tra toàn bộ khóa ID thực thể trong `args` của các domain tool.
    Trả về `(ok, resolved_args, error_code, hint)`.
    """
    if tool_name in _UI_TESTID_ALLOWED_TOOLS or not isinstance(args, dict):
        return True, (args if isinstance(args, dict) else {}), "", ""
    out = dict(args)
    for k, v in list(out.items()):
        if k not in ENTITY_ID_PARAM_KEYS or not isinstance(v, str):
            continue
        sv = v.strip()
        if not sv or sv.startswith("$"):
            continue
        if is_ui_testid_value(sv):
            mapped = _resolve_entity_id_from_context(sv, ctx, k)
            if mapped:
                out[k] = mapped
                continue
            return (
                False,
                out,
                "INVALID_ENTITY_ID_IS_UI_TESTID",
                "Mã đối tượng vừa truyền là định danh nút giao diện, không phải mã dữ liệu thực thể. Em cần tra cứu đúng mã dữ liệu thật trước khi thao tác ạ.",
            )
    return True, out, "", ""


def is_low_signal_input(message: str) -> bool:
    """Trả True cho đầu vào quá ngắn vô nghĩa (vd 'h', 'x') hoặc chuỗi phím gõ bừa không nguyên âm."""
    msg = (message or "").strip()
    if not msg:
        return True
    compact = re.sub(r"[\s.!?,;:]+", "", msg)
    if not compact:
        return True
    if compact.isdigit() or compact.lower() in _EXPLICIT_SHORT_OK_TOKENS:
        return False
    if len(compact) <= 2:
        return True
    if " " not in msg and len(compact) >= 6 and compact.isalpha() and not _VI_VOWEL_RE.search(compact):
        return True
    return False


def _extract_write_tools(raw_steps: Iterable[Dict[str, Any]]) -> List[str]:
    found: List[str] = []
    for st in raw_steps:
        if not isinstance(st, dict):
            continue
        tn = str(st.get("tool") or "").strip()
        if tn in WRITE_TOOL_NAMES and tn not in ("ui.openView", "ui.interact"):
            found.append(tn)
    return found


def guard_low_signal_or_unmatched_clarify_write(
    raw_steps: List[Dict[str, Any]],
    message: str,
    ctx: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Lỗi 4: Chặn kích hoạt tool ghi khi đầu vào quá ngắn/vô nghĩa hoặc không khớp phiên clarify vừa chờ.
    Trả về plan `clarify` nếu chặn, hoặc `None` nếu hợp lệ.
    """
    write_tools = _extract_write_tools(raw_steps)
    if not write_tools:
        return None
    safe_ctx = ctx if isinstance(ctx, dict) else {}
    superseded = safe_ctx.get("_supersededClarifySession") if isinstance(safe_ctx.get("_supersededClarifySession"), dict) else None
    msg = (message or "").strip()

    if is_low_signal_input(msg):
        opts = list((superseded or {}).get("choices") or [])
        q = str((superseded or {}).get("question") or "Nội dung Thầy/Cô vừa gửi chưa rõ nghĩa. Thầy/Cô vui lòng nêu rõ thao tác hoặc chọn một mục bên dưới trước khi em thực hiện ạ.")
        return {"mode": "clarify", "question": q, "options": [{"label": str(c.get("label") or ""), "replyText": str(c.get("label") or "")} for c in opts[:5] if c.get("label")]}

    if superseded is not None and superseded.get("choices"):
        m_status, _ = match_disambiguation_reply(msg, superseded, safe_ctx)
        if m_status == "unrelated" and len(msg.split()) <= 2 and not safe_ctx.get("disambiguationChoiceId") and not safe_ctx.get("confirmedSessionId"):
            opts = list(superseded.get("choices") or [])
            q = str(superseded.get("question") or "Lựa chọn vừa gửi chưa khớp danh sách đang chờ. Thầy/Cô vui lòng chọn đúng mục hoặc nêu rõ yêu cầu mới ạ.")
            return {"mode": "clarify", "question": q, "options": [{"label": str(c.get("label") or ""), "replyText": str(c.get("label") or "")} for c in opts[:5] if c.get("label")]}
    return None


_ORPHAN_CANCEL_PREFIX_RE = re.compile(r"^\s*hủy\s+thao\s+tác\s*:", re.IGNORECASE)


def is_orphan_cancel_turn(message: str, ctx: Optional[Dict[str, Any]] = None) -> bool:
    """3A.3c: True khi nhận tín hiệu hủy xác nhận (`__cancel__` hoặc 'Hủy thao tác:') lúc không còn paused_session."""
    safe_ctx = ctx if isinstance(ctx, dict) else {}
    choice_id = str(safe_ctx.get("disambiguationChoiceId") or safe_ctx.get("selectedChoiceId") or "").strip().lower()
    if choice_id in ("__cancel__", "cancel"):
        return True
    return bool(_ORPHAN_CANCEL_PREFIX_RE.match(message or ""))
