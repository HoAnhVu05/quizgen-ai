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

# Intent-guessing regexes removed (C6 Mục 10). Routing relies on ONNX Router & PAUSED flow state.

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


def is_repeated_clarify_turn(
    clarify_question: str,
    history: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    """B1: True nếu lượt trợ lý ngay trước đó đã hỏi làm rõ giống hệt (kiểm tra cấu trúc, không regex ý định)."""
    if not history:
        return False
    last_assistant = ""
    for msg in reversed(history):
        if isinstance(msg, dict) and str(msg.get("role") or "").lower() in ("assistant", "model"):
            last_assistant = str(msg.get("content") or msg.get("text") or "").strip()
            break
    if not last_assistant:
        return False
    q_clean = " ".join((clarify_question or "").strip().lower().split())
    prev_clean = " ".join(last_assistant.lower().split())
    if q_clean and len(q_clean) >= 16 and (q_clean == prev_clean or q_clean[:40] in prev_clean):
        return True
    return False


def is_clarify_question_compatible_with_groups(
    question: str,
    pending_tool: str = "",
    missing_slots: Optional[List[str]] = None,
) -> bool:
    """B2: Kiểm tra cấu trúc `pending_tool` và `missing_slots` trước khi gắn `disambiguation_choices` nhóm."""
    del question
    slots_low = {str(s).strip().lower() for s in (missing_slots or [])}
    group_slots = {"groupid", "targetid", "groupname", "targetname", "group"}
    if slots_low:
        return bool(slots_low & group_slots)
    return (pending_tool or "").strip() in ("qgroup.sendMessage", "qgroup.chatManage", "qgroup.group", "studyGroup.manage")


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

    if isinstance(existing_wm, dict) and isinstance(existing_wm.get("pendingWorkflow"), dict):
        for st in steps:
            if str(st.get("tool") or "").strip() == "exam.reviewAction" and st.get("ok"):
                args_s = st.get("args") if isinstance(st.get("args"), dict) else {}
                if str(args_s.get("reviewAction") or "").lower() == "proceed_to_bank":
                    updated = dict(existing_wm["pendingWorkflow"])
                    updated["stage"] = "ready_to_assign"
                    updated["note"] = "Bộ câu hỏi đã chuyển sang Bước 4; kiểm tra Kho đề để lấy examId rồi giao cho lớp đích."
                    return True, updated

    del msg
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
    D2: Chỉ chặn rơi vào `casual` (0 tool) khi trạng thái phiên thực sự đang `PAUSED` chờ làm rõ
    (hoặc follow-up ngay sau 1 thao tác UI). KHÔNG đoán ý định bằng regex hay ép vì `has_active_wm`.
    """
    del history
    msg = (message or "").strip()
    if not msg or not has_paused_clarify:
        return None
    try:
        from .input_and_entity_guard import is_low_signal_input
    except ImportError:
        from src.quanta_v3.input_and_entity_guard import is_low_signal_input  # type: ignore
    if is_low_signal_input(msg):
        return None
    domains: List[str] = []
    scr_dom = _SCREEN_TO_DOMAIN_MAP.get((screen or "").strip().lower())
    if scr_dom:
        domains.append(scr_dom)
    if isinstance(wm, dict) and isinstance(wm.get("pendingWorkflow"), dict):
        domains.extend(["study_groups", "review_bank_export"])
    if not domains:
        domains.extend(["forum", "qgroup", "study_groups", "docs_generate"])
    return list(dict.fromkeys(domains))
