# -*- coding: utf-8 -*-
"""
Quanta v3.5 — Group Clarify, Working Memory Hygiene & Pending Workflow (`group_and_workflow_guard.py`):
- Nhóm B1: Nhận diện phạm vi broadcast ("tất cả các nhóm/lớp") & chống vòng lặp hỏi làm rõ >= 2 lượt.
- Nhóm B2: Chặn gắn nút chọn nhóm khi câu hỏi làm rõ của LLM đang hỏi về sách/đề/nội dung khác.
- Nhóm B3: Làm sạch tên hiển thị (cấm lưu mã ID như `sgrp-xxx` vào `name`) & làm giàu tiêu đề thật trước khi confirm.
- Nhóm B4: Theo dõi kế hoạch đa bước (`pendingWorkflow`: tạo đề -> lưu kho -> giao lớp).
- Nhóm D2: Chặn rơi xuống `casual` (0 tool) khi trạng thái phiên đang chờ làm rõ/thực thể hoạt động.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

_INTERNAL_ID_RE = re.compile(
    r"^(?:(?:sgrp|sg|qg|qgrp|dm|tb|doc|post|exam|ex|asg|tk|ord|usr|lec|stu|msg|att|sdm)[-_][a-z0-9_-]{3,}|"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$",
    re.IGNORECASE,
)

_BROADCAST_ALL_GROUPS_RE = re.compile(
    r"(?:\b(?:tất\s*cả|toàn\s*bộ|mọi)\s+(?:các\s+)?(?:nhóm|lớp(?:\s*học(?:\s*tập)?)?|kênh(?:\s*học\s*tập)?|hội\s*nhóm)\b|"
    r"\bgửi\s+(?:tất\s*cả|hết|đồng\s*loạt)\b|"
    r"^\s*(?:tất\s*cả(?:\s+luôn|\s+các\s+(?:nhóm|lớp))?|mọi\s+(?:nhóm|lớp)|hết\s+luôn|gửi\s+hết)\s*[.!?]*\s*$)",
    re.IGNORECASE,
)

_GROUP_ASK_RE = re.compile(
    r"\b(?:nhóm|lớp(?:\s*học(?:\s*tập)?)?|kênh(?:\s*học\s*tập)?|hội\s*nhóm|người\s*nhận|phòng\s*chat|bạn\s*nào|mục\s*nào)\b",
    re.IGNORECASE,
)
_NON_GROUP_ASK_RE = re.compile(
    r"\b(?:giáo\s*trình|sách|tài\s*liệu|chương|đề\s*thi|câu\s*hỏi|tiêu\s*đề|nội\s*dung\s*bài|bài\s*thơ|thời\s*gian|mấy\s*phút)\b",
    re.IGNORECASE,
)

_CLARIFY_MSG_RE = re.compile(
    r"(?:muốn\s+(?:chọn|gửi|dùng|gọi|nhắn|đăng|tạo|lưu|giao)[^.!]*\?|"
    r"tìm\s+thấy\s+nhiều\s+(?:nhóm|lớp|kết\s*quả|giảng\s*viên)|"
    r"vui\s+lòng\s+chọn\s+1\s+mục|"
    r"bạn\s+muốn\s+đăng\s+bài)",
    re.IGNORECASE,
)

_PURE_CASUAL_CHITCHAT_RE = re.compile(
    r"^\s*(?:hi+|he+l+o+|hey+|a+\s*l+o+|xin\s*chào|chào(?:\s+(?:bạn|em|quanta|ad|thầy|cô|buổi\s+\w+))?|"
    r"cảm\s*ơn(?:\s+\w+){0,3}|thanks?(?:\s+you)?|ok+|oke+|tạm\s*biệt|bye+|"
    r"hôm\s*nay\s+(?:là\s+)?(?:ngày|thứ)|mấy\s*giờ\s*rồi|bạn\s+(?:là\s+ai|khỏe\s+không)|"
    r"em\s+khỏe\s+không|kể\s+chuyện\s+cười|chúc\s+mừng)\s*[.!?]*\s*$",
    re.IGNORECASE,
)

_ASSIGN_LATER_RE = re.compile(
    r"\b(?:giao|assign)\b[^.\n]{0,50}\b(?:lớp|kênh|nhóm)\s*([A-Za-zÀ-ỹ0-9_-]{2,30})?",
    re.IGNORECASE,
)
_OPEN_DELAY_RE = re.compile(r"mở\s*(?:bài\s*thi|đề)?\s*sau\s*(\d{1,4})\s*(phút|giờ|tiếng)", re.IGNORECASE)

_SCREEN_TO_DOMAIN_MAP: Dict[str, str] = {
    "upload": "docs_generate",
    "generate": "docs_generate",
    "review": "review_bank_export",
    "bank": "review_bank_export",
    "qgroup": "qgroup",
    "forum": "forum",
    "study_groups": "study_groups",
    "student_groups": "study_groups",
    "support": "billing_support",
    "pricing": "billing_support",
    "profile": "billing_support",
}


def is_broadcast_all_groups_intent(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    """B1: True khi user chỉ rõ phạm vi gửi tới TẤT CẢ / mọi nhóm hoặc lớp."""
    msg = (message or "").strip()
    if not msg:
        return False
    if _BROADCAST_ALL_GROUPS_RE.search(msg):
        return True
    return False


def is_repeated_clarify_turn(
    clarify_question: str,
    history: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    """B1: True nếu lượt trợ lý ngay trước đó đã hỏi làm rõ rồi (không cho lặp >= 2 lượt liền)."""
    if not history:
        return False
    last_assistant = ""
    for msg in reversed(history):
        if isinstance(msg, dict) and str(msg.get("role") or "").lower() in ("assistant", "model"):
            last_assistant = str(msg.get("content") or msg.get("text") or "").strip()
            break
    if not last_assistant:
        return False
    q_clean = re.sub(r"\s+", " ", (clarify_question or "").strip().lower())
    prev_clean = re.sub(r"\s+", " ", last_assistant.lower())
    if q_clean and len(q_clean) >= 16 and (q_clean == prev_clean or q_clean[:40] in prev_clean):
        return True
    if _CLARIFY_MSG_RE.search(last_assistant) and _CLARIFY_MSG_RE.search(clarify_question or ""):
        if "nhiều nhóm" in prev_clean and "nhiều nhóm" in q_clean:
            return True
    return False


def is_clarify_question_compatible_with_groups(
    question: str,
    pending_tool: str = "",
    missing_slots: Optional[List[str]] = None,
) -> bool:
    """
    B2: Guard chỉ được gắn `disambiguation_choices` nhóm khi câu hỏi khớp chủ đề nhóm.
    Nếu LLM đang hỏi về sách/giáo trình/đề/nội dung mà KHÔNG hỏi về nhóm ⇒ trả False.
    """
    q = (question or "").strip()
    if not q:
        return True
    asks_group = bool(_GROUP_ASK_RE.search(q))
    asks_non_group = bool(_NON_GROUP_ASK_RE.search(q))
    if asks_non_group and not re.search(
        r"(?:nhóm\s+nào|lớp\s+nào|kênh\s+nào|mục\s+nào|người\s+nhận\s+nào|gửi\s+vào\s+nhóm\s+nào|chọn\s+(?:nhóm|lớp|mục))",
        q,
        re.IGNORECASE,
    ):
        return False
    if asks_group:
        return True
    slots_low = {str(s).strip().lower() for s in (missing_slots or [])}
    if slots_low and not (slots_low & {"groupid", "targetid", "groupname", "targetname", "group"}):
        return False
    if (pending_tool or "").strip() in ("qgroup.sendMessage", "qgroup.chatManage", "qgroup.group", "studyGroup.manage") and not asks_non_group:
        return True
    return False


def clean_entity_display_name(raw_name: Any, entity_id: str = "") -> str:
    """B3: Chặn lưu mã ID nội bộ (vd `sgrp-0820fca120`) vào trường `name`/`title`."""
    nm = str(raw_name or "").strip()
    if not nm:
        return ""
    eid = str(entity_id or "").strip()
    if eid and nm.lower() == eid.lower():
        return ""
    if _INTERNAL_ID_RE.match(nm):
        return ""
    return nm


def _find_title_in_outputs(step_outputs: Dict[str, Any], target_id: str, list_keys: Tuple[str, ...], name_keys: Tuple[str, ...]) -> str:
    if not isinstance(step_outputs, dict) or not target_id:
        return ""
    for out in step_outputs.values():
        if not isinstance(out, dict) or not out.get("ok"):
            continue
        for lk in list_keys:
            arr = out.get(lk)
            if not isinstance(arr, list):
                continue
            for it in arr:
                if isinstance(it, dict) and str(it.get("id") or "").strip() == target_id:
                    for nk in name_keys:
                        cand = clean_entity_display_name(it.get(nk), target_id)
                        if cand:
                            return cand
    return ""


def enrich_confirm_args_from_context(
    tool_name: str,
    resolved_args: Dict[str, Any],
    step_outputs: Dict[str, Any],
    snapshot: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """B3: Làm giàu tiêu đề/tên hiển thị thật trước khi dựng hộp thoại `PAUSED_CONFIRM`."""
    if not isinstance(resolved_args, dict):
        return resolved_args
    out_args = dict(resolved_args)
    wm = (snapshot or {}).get("workingMemory") if isinstance((snapshot or {}).get("workingMemory"), dict) else {}
    tn = (tool_name or "").strip()

    if tn == "forum.managePost":
        pid = str(out_args.get("postId") or out_args.get("id") or "").strip()
        cur_t = clean_entity_display_name(out_args.get("title"), pid)
        if not cur_t:
            real_t = _find_title_in_outputs(step_outputs, pid, ("items", "posts"), ("title", "name"))
            if not real_t and isinstance(wm.get("lastPost"), dict):
                lp = wm["lastPost"]
                if not pid or str(lp.get("id") or "").strip() == pid:
                    real_t = clean_entity_display_name(lp.get("title"), pid)
            if real_t:
                out_args["title"] = real_t

    elif tn == "studyGroup.manage":
        gid = str(out_args.get("groupId") or out_args.get("group_id") or "").strip()
        cur_n = clean_entity_display_name(out_args.get("groupName") or out_args.get("name"), gid)
        if not cur_n:
            real_n = _find_title_in_outputs(step_outputs, gid, ("items", "groups", "studyGroups"), ("name", "title"))
            if not real_n and isinstance(wm.get("lastStudyGroup"), dict):
                ls = wm["lastStudyGroup"]
                if not gid or str(ls.get("id") or "").strip() == gid:
                    real_n = clean_entity_display_name(ls.get("name"), gid)
            if real_n:
                out_args["groupName"] = real_n

    elif tn == "exam.reviewAction":
        eid = str(out_args.get("examId") or out_args.get("exam_id") or "").strip()
        cur_e = clean_entity_display_name(out_args.get("examTitle"), eid)
        if not cur_e:
            real_e = _find_title_in_outputs(step_outputs, eid, ("items", "exams"), ("title", "name"))
            if not real_e and isinstance(wm.get("lastExam"), dict):
                le = wm["lastExam"]
                if not eid or str(le.get("id") or "").strip() == eid:
                    real_e = clean_entity_display_name(le.get("title"), eid)
            if real_e:
                out_args["examTitle"] = real_e

    return out_args


def extract_pending_workflow_update(
    user_message: str,
    steps_executed: Any,
    step_outputs: Any,
    existing_wm: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    B4: Phát hiện và lưu/xóa `pendingWorkflow` cho chuỗi đa bước (vd tạo đề -> lưu kho -> giao lớp).
    Trả về `(should_update, value)` — `value=None` nghĩa là đã hoàn tất, cần xóa khỏi memory.
    """
    steps = [s for s in (steps_executed or []) if isinstance(s, dict) and not s.get("fromPriorTurn")]
    outputs = step_outputs if isinstance(step_outputs, dict) else {}
    msg = (user_message or "").strip()

    for st in steps:
        tn = str(st.get("tool") or "").strip()
        if tn == "studyGroup.manage" and st.get("ok"):
            args_s = st.get("args") if isinstance(st.get("args"), dict) else {}
            if str(args_s.get("action") or "").lower() == "assign_exam":
                return True, None

    gen_step = next((st for st in steps if str(st.get("tool") or "").strip() == "exam.generate" and st.get("ok")), None)
    if gen_step is not None:
        m_assign = _ASSIGN_LATER_RE.search(msg)
        if m_assign:
            sid = str(gen_step.get("id") or "")
            gout = outputs.get(sid) if isinstance(outputs.get(sid), dict) else {}
            vc_p = ((gout.get("v3_command") or {}).get("params") or {}) if isinstance(gout.get("v3_command"), dict) else {}
            target_cls = (m_assign.group(1) or "").strip()
            delay_m = _OPEN_DELAY_RE.search(msg)
            open_delay_min = None
            if delay_m:
                n = int(delay_m.group(1))
                open_delay_min = n * 60 if delay_m.group(2).lower() in ("giờ", "tiếng") else n
            wf: Dict[str, Any] = {
                "goal": "generate_and_assign_exam",
                "stage": "awaiting_exam_save",
                "bookId": str(vc_p.get("bookId") or "").strip(),
                "bookName": clean_entity_display_name(vc_p.get("bookName")),
                "targetGroupName": target_cls,
                "openDelayMinutes": open_delay_min,
                "note": "Bộ câu hỏi đang sinh ở Bước 2/3, chưa lưu thành đề thi (examId) trong Kho đề. Khi giao lớp, kiểm tra Kho đề trước; TUYỆT ĐỐI KHÔNG gọi lại exam.generate.",
            }
            return True, wf

    if isinstance(existing_wm, dict) and isinstance(existing_wm.get("pendingWorkflow"), dict):
        for st in steps:
            if str(st.get("tool") or "").strip() == "exam.reviewAction" and st.get("ok"):
                args_s = st.get("args") if isinstance(st.get("args"), dict) else {}
                if str(args_s.get("reviewAction") or "").lower() == "proceed_to_bank":
                    updated = dict(existing_wm["pendingWorkflow"])
                    updated["stage"] = "ready_to_assign"
                    updated["note"] = "Bộ câu hỏi đã chuyển sang Bước 4; kiểm tra Kho đề để lấy examId rồi giao cho lớp đích."
                    return True, updated

    return False, None


def format_pending_workflow_prompt_line(wm: Optional[Dict[str, Any]]) -> str:
    """B4: Sinh dòng nhắc ngắn gọn đưa vào Planner prompt khi đang có kế hoạch đa bước dở dang."""
    pw = (wm or {}).get("pendingWorkflow") if isinstance(wm, dict) else None
    if not isinstance(pw, dict) or not pw.get("goal"):
        return ""
    cls_txt = f" cho lớp '{pw.get('targetGroupName')}'" if pw.get("targetGroupName") else ""
    delay_txt = f", hẹn mở sau {pw.get('openDelayMinutes')} phút" if pw.get("openDelayMinutes") else ""
    return (
        f"- KẾ HOẠCH ĐA BƯỚC ĐANG CHỜ (`pendingWorkflow`, stage=`{pw.get('stage')}`): "
        f"mục tiêu `{pw.get('goal')}`{cls_txt}{delay_txt}. {pw.get('note', '')}"
    )


def should_prevent_casual_downgrade(
    message: str,
    screen: str,
    history: Optional[List[Dict[str, Any]]],
    wm: Optional[Dict[str, Any]],
    has_paused_clarify: bool = False,
) -> Optional[List[str]]:
    """
    D2: Chặn rơi vào `casual` (0 tool) dựa trên trạng thái phiên (KHÔNG dùng regex câu cụ thể).
    Trả về danh sách domain cần ép sang `action_command`, hoặc `None` nếu thực sự là trò chuyện.
    """
    msg = (message or "").strip()
    if not msg or _PURE_CASUAL_CHITCHAT_RE.match(msg):
        return None
    try:
        from .input_and_entity_guard import is_low_signal_input
    except ImportError:
        from src.quanta_v3.input_and_entity_guard import is_low_signal_input  # type: ignore
    if is_low_signal_input(msg):
        return None
    if msg.startswith("?") or len(msg) > 65:
        return None

    domains: List[str] = []
    scr_dom = _SCREEN_TO_DOMAIN_MAP.get((screen or "").strip().lower())

    prev_assistant = ""
    for h in reversed(history or []):
        if isinstance(h, dict) and str(h.get("role") or "").lower() in ("assistant", "model"):
            prev_assistant = str(h.get("content") or h.get("text") or "").strip()
            break

    if has_paused_clarify or (prev_assistant and _CLARIFY_MSG_RE.search(prev_assistant)):
        if scr_dom:
            domains.append(scr_dom)
        if isinstance(wm, dict) and isinstance(wm.get("pendingWorkflow"), dict):
            domains.extend(["study_groups", "review_bank_export"])
        if not domains:
            domains.extend(["forum", "qgroup", "study_groups", "docs_generate"])
        return list(dict.fromkeys(domains))

    has_active_wm = isinstance(wm, dict) and any(
        isinstance(wm.get(k), dict) and wm.get(k)
        for k in ("lastPost", "lastQGroup", "lastStudyGroup", "lastDoc", "lastExam", "pendingWorkflow")
    )
    if has_active_wm and scr_dom and len(msg) <= 32:
        domains.append(scr_dom)
        if isinstance((wm or {}).get("pendingWorkflow"), dict):
            domains.extend(["study_groups", "review_bank_export"])
        return list(dict.fromkeys(domains))

    # Lượt follow-up ngắn ngay sau 1 thao tác UI thực sự (click/link/navigate) không được hạ xuống casual 0-tool
    last_ui = wm.get("lastUiAction") if isinstance(wm, dict) else None
    if isinstance(last_ui, dict) and last_ui.get("ok") and len(msg) <= 45:
        out_doms = ["navigation_ui"]
        if scr_dom:
            out_doms.append(scr_dom)
        return list(dict.fromkeys(out_doms))

    return None
