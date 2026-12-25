# -*- coding: utf-8 -*-
"""
Quanta v3.3 — StudyGroup Helpers (`executors/study_group_helpers.py`):
Tách helper tra cứu thành viên, chấm/khóa bài thi và thao tác tin nhắn lớp học tập
để giữ `study_group_exec.py` gọn (<350 dòng).
"""

from __future__ import annotations

from typing import Any, Callable, Dict
from urllib.parse import quote

from .common import http_json_with_status, match_text_score, norm_result, parse_bool_arg


def build_sg_v3_result(
    item_id: str,
    target_name: str,
    intent_summary: str,
    params: Dict[str, Any],
    delta_payload: Dict[str, Any],
    extra: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    visual_steps = [
        {"kind": "navigate", "screen": "qgroup", "label": "Mở Hội nhóm Q-Group (# Kênh học tập)"},
        {"kind": "sync_spotlight", "testId": "qgroup-sidebar-create-study-btn", "label": intent_summary},
    ]
    cmd_obj = {
        "commandId": "studyGroup.manage",
        "command": "studyGroup.manage",
        "targetScreen": "qgroup",
        "syncDomain": "study_groups",
        "params": params,
        "deltaPayload": delta_payload,
        "visualSteps": visual_steps,
    }
    act = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "qgroup",
            "actionType": "v3_command",
            "commandId": "studyGroup.manage",
            "targetName": target_name or "Nhóm học tập",
            "intentSummary": intent_summary,
            "params": params,
            "payload": params,
            "v3Command": cmd_obj,
        },
    }
    return norm_result(True, item_id=item_id, action=act, extra={"v3_command": cmd_obj, **(extra or {})})


async def resolve_member_id_http(base_url: str, headers: Dict[str, str], gid: str, args: Dict[str, Any]) -> Tuple[str, Optional[Dict[str, Any]]]:
    raw_mid = str(args.get("memberId") or args.get("member_id") or "").strip()
    if raw_mid.startswith("sgm-"):
        return raw_mid, None
    target_em = str(args.get("studentEmail") or args.get("student_email") or args.get("targetEmail") or "").strip().lower()
    target_nm = str(args.get("studentName") or args.get("student_name") or ("" if "@" in raw_mid else raw_mid)).strip()
    if not target_em and "@" in raw_mid:
        target_em = raw_mid.lower()
    if not target_em and not target_nm:
        return raw_mid, None
    res = await http_json_with_status("GET", f"{base_url}/student/groups/{quote(gid, safe='')}/members", headers=headers, timeout=3.5)
    mems = (res.get("data") or {}).get("members") if res.get("ok") and isinstance(res.get("data"), dict) else []
    if not isinstance(mems, list):
        return raw_mid, None
    for m in mems:
        if not isinstance(m, dict):
            continue
        if raw_mid and str(m.get("id") or "") == raw_mid:
            return raw_mid, None
        if target_em and str(m.get("studentEmail") or "").strip().lower() == target_em:
            return str(m.get("id") or ""), None
    if target_nm:
        scored = [(-match_text_score(target_nm, f"{m.get('studentName', '')} {m.get('studentCode', '')}"), i, m) for i, m in enumerate(mems) if isinstance(m, dict)]
        scored = [s for s in scored if -s[0] > 0.0]
        scored.sort(key=lambda x: (x[0], x[1]))
        if len(scored) >= 2:
            tn_low = target_nm.strip().lower()
            exact = [
                s for s in scored
                if str(s[2].get("studentName") or "").strip().lower() == tn_low
                or str(s[2].get("studentCode") or "").strip().lower() == tn_low
                or -s[0] >= 0.95
            ]
            if len(exact) == 1:
                return str(exact[0][2].get("id") or ""), None
            return "", norm_result(
                False,
                item_id=gid,
                error="AMBIGUOUS_STUDENT_MEMBER",
                extra={
                    "candidates": [
                        {"id": s[2].get("id"), "studentName": s[2].get("studentName"), "studentEmail": s[2].get("studentEmail", "")}
                        for s in scored[:6]
                    ],
                    "hint": f"Tìm thấy {len(scored)} sinh viên khớp '{target_nm}'. Thầy/Cô vui lòng nêu rõ họ tên đầy đủ hoặc email sinh viên ạ.",
                },
            )
        if scored:
            return str(scored[0][2].get("id") or ""), None
    return raw_mid, None


async def exec_attempt_action(
    action: str,
    args: Dict[str, Any],
    base_url: str,
    headers: Dict[str, str],
    gid: str,
    v3_fn: Callable[..., Dict[str, Any]] = build_sg_v3_result,
) -> Dict[str, Any]:
    att_id = str(args.get("attemptId") or args.get("attempt_id") or "").strip()
    if not att_id:
        return norm_result(False, error="MISSING_ATTEMPT_ID")
    if action == "lock_attempt":
        res = await http_json_with_status("POST", f"{base_url}/student/attempts/{quote(att_id, safe='')}/lock", headers=headers, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, item_id=att_id, error=str(res.get("error") or "LOCK_ATTEMPT_FAILED"))
        p = {"action": "lock_attempt", "attemptId": att_id, "groupId": gid, "alreadyExecutedByBackend": True}
        return v3_fn(att_id, att_id, f"Khóa bài làm {att_id}", p, {**p, **(res.get("data") or {})}, extra=res.get("data") if isinstance(res.get("data"), dict) else None)
    raw_grades = args.get("grades") if isinstance(args.get("grades"), dict) else {}
    grades_map: Dict[str, Dict[str, Any]] = {}
    for qk, qv in raw_grades.items():
        if isinstance(qv, dict) and qv.get("score") is not None:
            grades_map[str(qk)] = {"score": float(qv["score"]), **({"maxScore": float(qv["maxScore"])} if qv.get("maxScore") is not None else {}), "comment": str(qv.get("comment") or "")}
    raw_grade_items = args.get("gradeItems") if isinstance(args.get("gradeItems"), list) else []
    for item in raw_grade_items:
        if isinstance(item, dict) and item.get("questionId") and item.get("score") is not None:
            qid_item = str(item["questionId"]).strip()
            if qid_item:
                grades_map[qid_item] = {
                    "score": float(item["score"]),
                    **({"maxScore": float(item["maxScore"])} if item.get("maxScore") is not None else {}),
                    "comment": str(item.get("comment") or ""),
                }
    if not grades_map and args.get("questionId") and args.get("score") is not None:
        grades_map[str(args["questionId"]).strip()] = {"score": float(args["score"]), "comment": str(args.get("comment") or "")}
    if not grades_map:
        return norm_result(False, item_id=att_id, error="MISSING_MANUAL_GRADES")
    res = await http_json_with_status("POST", f"{base_url}/student/attempts/{quote(att_id, safe='')}/grade-manual", headers=headers, json_body={"grades": grades_map}, timeout=6.0)
    if not res.get("ok"):
        return norm_result(False, item_id=att_id, error=str(res.get("error") or "GRADE_MANUAL_FAILED"))
    d = res.get("data") if isinstance(res.get("data"), dict) else {}
    p = {"action": "grade_manual", "attemptId": att_id, "groupId": gid, "score": d.get("score"), "alreadyExecutedByBackend": True}
    return v3_fn(att_id, att_id, f"Chấm điểm tự luận bài làm {att_id}", p, {**p, **d}, extra=d)


async def exec_study_msg_action(
    action: str,
    args: Dict[str, Any],
    base_url: str,
    headers: Dict[str, str],
    gid: str,
    gname: str,
    v3_fn: Callable[..., Dict[str, Any]] = build_sg_v3_result,
) -> Dict[str, Any]:
    mid = str(args.get("messageId") or args.get("message_id") or "").strip()
    if not mid:
        return norm_result(False, item_id=gid, error="MISSING_MESSAGE_ID")
    msg_url = f"{base_url}/student/groups/{quote(gid, safe='')}/messages/{quote(mid, safe='')}"
    if action == "pin_message":
        want_p = parse_bool_arg(args.get("pinned"), default=None)
        res = await http_json_with_status("POST", f"{msg_url}/pin", headers=headers, timeout=4.0)
        if not res.get("ok"):
            return norm_result(False, item_id=mid, error=str(res.get("error") or "PIN_STUDY_MESSAGE_FAILED"))
        is_p = bool((res.get("data") or {}).get("isPinned")) if isinstance(res.get("data"), dict) else True
        if want_p is not None and is_p != bool(want_p):
            res2 = await http_json_with_status("POST", f"{msg_url}/pin", headers=headers, timeout=4.0)
            if res2.get("ok") and isinstance(res2.get("data"), dict):
                is_p = bool(res2["data"].get("isPinned"))
        p = {"action": "pin_message", "groupId": gid, "messageId": mid, "isPinned": is_p, "alreadyExecutedByBackend": True}
        return v3_fn(mid, gname, f"{'Ghim' if is_p else 'Bỏ ghim'} tin nhắn lớp {gname}", p, p)
    if action == "delete_message":
        res = await http_json_with_status("DELETE", msg_url, headers=headers, timeout=4.0)
        if not res.get("ok"):
            return norm_result(False, item_id=mid, error=str(res.get("error") or "DELETE_STUDY_MESSAGE_FAILED"))
        p = {"action": "delete_message", "groupId": gid, "messageId": mid, "alreadyExecutedByBackend": True}
        return v3_fn(mid, gname, f"Xóa tin nhắn lớp {gname}", p, p)
    if action == "edit_message":
        txt = str(args.get("content") or args.get("message") or args.get("text") or "").strip()
        if not txt:
            return norm_result(False, item_id=mid, error="MISSING_MESSAGE_CONTENT")
        res = await http_json_with_status("PUT", msg_url, headers=headers, json_body={"text": txt}, timeout=4.0)
        if not res.get("ok"):
            return norm_result(False, item_id=mid, error=str(res.get("error") or "EDIT_STUDY_MESSAGE_FAILED"))
        p = {"action": "edit_message", "groupId": gid, "messageId": mid, "text": txt, "alreadyExecutedByBackend": True}
        return v3_fn(mid, gname, f"Sửa tin nhắn lớp {gname}", p, p)
    emoji = str(args.get("emoji") or "").strip()
    if not emoji:
        return norm_result(False, item_id=mid, error="MISSING_EMOJI")
    res = await http_json_with_status("POST", f"{msg_url}/react", headers=headers, json_body={"emoji": emoji}, timeout=4.0)
    if not res.get("ok"):
        return norm_result(False, item_id=mid, error=str(res.get("error") or "REACT_STUDY_MESSAGE_FAILED"))
    p = {"action": "react_message", "groupId": gid, "messageId": mid, "emoji": emoji, "alreadyExecutedByBackend": True}
    return v3_fn(mid, gname, f"Thả cảm xúc {emoji} trong lớp {gname}", p, {**p, **(res.get("data") or {})})
