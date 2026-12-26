# -*- coding: utf-8 -*-
"""
Quanta v3.3 — StudyGroup Executor (`executors/study_group_exec.py`):
- `studyGroup.list`: `lecturer | my | public | members | announcements | assignments | alerts | analytics`
- `studyGroup.manage`: `create_group | update_group | delete_group | join_group | leave_group |
  invite_lecturer | member_action | approve_all | post_announcement | assign_exam |
  toggle_close_assignment | delete_assignment | send_message`
Tất cả gọi HTTP-first tới `STUDENT_SERVICE_URL` (`student-service:8009`).
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from .common import (
    build_internal_headers, document_service_url, extract_search_query, http_get_json, http_json_with_status,
    match_text_score, norm_result, parse_bool_arg, parse_bounded_int, resolve_verified_user_profile, student_service_url,
)
from .exam_helpers import load_saved_exam_questions_async, normalize_questions_for_export
from .social_helpers import search_lecturers_async
from .study_group_helpers import (
    build_sg_v3_result as _sg_v3_result,
    exec_attempt_action as _exec_attempt_action,
    exec_study_msg_action as _exec_study_msg_action,
    resolve_member_id_http as _resolve_member_id_http,
)

_STAFF_ROLES = {"lecturer", "head_of_department", "admin"}


async def _resolve_actor(ctx: Dict[str, Any]) -> Tuple[Dict[str, Any], str, str, str, Dict[str, str], str]:
    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    prof = await asyncio.to_thread(resolve_verified_user_profile, uid, email, ctx)
    eff_uid = str(prof.get("user_id") or uid).strip()
    eff_email = str(prof.get("email") or email).strip().lower()
    eff_role = str(prof.get("role") or ctx.get("verifiedUserRole") or ctx.get("userRole") or ctx.get("role") or "").strip().lower()
    return prof, eff_uid, eff_email, eff_role, build_internal_headers(eff_uid, eff_email, eff_role, ctx), str(ctx.get("userName") or eff_email.split("@")[0] or "Giảng viên").strip()


async def _resolve_group_id_http(base_url: str, headers: Dict[str, str], email: str, role: str, group_id: str, group_name: str) -> Tuple[str, str, Optional[Dict[str, Any]]]:
    if group_id:
        clean_gn = str(group_name or "").strip()
        if clean_gn.lower() == group_id.strip().lower() or clean_gn.lower().startswith(("sgrp-", "sg-")):
            clean_gn = ""
        return group_id, clean_gn, None
    if not group_name:
        return "", "", None
    ep = "/student/groups/lecturer" if role in _STAFF_ROLES else "/student/groups/my"
    q_key = "lecturer_email" if role in _STAFF_ROLES else "student_email"
    res = await http_json_with_status("GET", f"{base_url}{ep}", headers=headers, params={q_key: email}, timeout=3.0)
    groups = (res.get("data") or {}).get("groups") if res.get("ok") and isinstance(res.get("data"), dict) else []
    if not isinstance(groups, list) or not groups:
        return "", group_name, None
    scored = [
        (-match_text_score(group_name, f"{g.get('name', '')} {g.get('subject', '')} {g.get('joinCode', '')}"), i, g)
        for i, g in enumerate(groups)
        if isinstance(g, dict)
    ]
    scored = [s for s in scored if -s[0] > 0.0]
    scored.sort(key=lambda x: (x[0], x[1]))
    if not scored:
        return "", group_name, None
    if len(scored) >= 2:
        gn_low = group_name.strip().lower()
        exact = [
            s for s in scored
            if str(s[2].get("name") or "").strip().lower() == gn_low
            or str(s[2].get("joinCode") or "").strip().lower() == gn_low
            or -s[0] >= 0.95
        ]
        if len(exact) == 1:
            scored = exact
        else:
            return "", group_name, norm_result(
                False,
                error="AMBIGUOUS_STUDY_GROUP",
                extra={
                    "candidates": [
                        {"id": s[2].get("id"), "name": s[2].get("name"), "subject": s[2].get("subject", "")}
                        for s in scored[:6]
                    ],
                    "hint": f"Tìm thấy {len(scored)} lớp học tập khớp '{group_name}'. Thầy/Cô vui lòng nêu rõ tên lớp học tập cần thao tác ạ.",
                },
            )
    best = scored[0][2]
    return str(best.get("id") or ""), str(best.get("name") or group_name), None


def _guard_qgroup_id_for_study_tool(gid: str) -> Optional[Dict[str, Any]]:
    """Chặn ID hội thoại/nhóm Q-Group (`qg-*` / `dm-*`) khi bị định tuyến nhầm vào `studyGroup.*`."""
    low = (gid or "").strip().lower()
    if low.startswith(("qg-", "dm-")):
        return norm_result(
            False,
            item_id=gid,
            error="USE_QGROUP_TOOL_FOR_QG",
            extra={"hint": "Đây là nhóm chat Q-Group, không phải lớp học tập. Em sẽ xử lý ở phần Q-Group; Thầy/Cô vui lòng xác nhận lại đối tượng ạ."},
        )
    return None


async def exec_study_group_list(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    """Tra cứu nhóm học tập, thành viên, thông báo, bài giao, cảnh báo SEB và bảng điểm."""
    _, eff_uid, eff_email, eff_role, headers, _ = await _resolve_actor(ctx)
    if not eff_email and eff_uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    default_scope = "lecturer" if eff_role in _STAFF_ROLES else "my"
    scope = str(args.get("scope") or default_scope).strip().lower()
    valid_scopes = ("lecturer", "my", "public", "preview", "members", "announcements", "assignments", "alerts", "analytics", "messages", "live_monitor", "attempt_review")
    if scope not in valid_scopes:
        return norm_result(False, error=f"UNSUPPORTED_STUDY_GROUP_SCOPE:{scope}")

    limit, lim_ok = parse_bounded_int(args.get("limit"), 20, min_val=1, max_val=50)
    if not lim_ok or limit is None:
        return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải từ 1 đến 50."})

    base_url = student_service_url()
    search_q = extract_search_query(args)
    gid = str(args.get("groupId") or args.get("group_id") or "").strip()
    gname = str(args.get("groupName") or args.get("name") or "").strip()

    if scope == "preview":
        jcode = str(args.get("joinCode") or args.get("join_code") or search_q or gname or "").strip()
        if not jcode:
            return norm_result(False, error="MISSING_JOIN_CODE")
        res = await http_json_with_status("GET", f"{base_url}/student/groups/preview/{quote(jcode, safe='')}", headers=headers, timeout=3.5)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=jcode, error=str(res.get("error") or "STUDY_GROUP_PREVIEW_NOT_FOUND"))
        grp = res["data"].get("group") if isinstance(res["data"].get("group"), dict) else res["data"]
        return norm_result(True, item_id=str(grp.get("id") or jcode), items=[grp], extra={"group": grp, **res["data"]})

    if scope in ("lecturer", "my", "public", "alerts"):
        if scope == "public":
            jcode_filter = str(args.get("joinCode") or args.get("join_code") or search_q or "").strip().upper()
            if not jcode_filter:
                return norm_result(
                    True,
                    items=[],
                    extra={
                        "groups": [],
                        "count": 0,
                        "hint": "Để bảo vệ quyền riêng tư, vui lòng nhập chính xác mã lớp học tập để tìm lớp chưa tham gia ạ.",
                    },
                )
            res_prev = await http_json_with_status("GET", f"{base_url}/student/groups/preview/{quote(jcode_filter, safe='')}", headers=headers, timeout=3.5)
            if not res_prev.get("ok") or not isinstance(res_prev.get("data"), dict):
                return norm_result(
                    True,
                    items=[],
                    extra={
                        "groups": [],
                        "count": 0,
                        "hint": "Không tìm thấy lớp học tập khớp chính xác mã lớp vừa nhập ạ.",
                    },
                )
            grp = res_prev["data"].get("group") if isinstance(res_prev["data"].get("group"), dict) else res_prev["data"]
            g_code = str(grp.get("joinCode") or grp.get("join_code") or "").strip().upper()
            if g_code != jcode_filter:
                return norm_result(
                    True,
                    items=[],
                    extra={
                        "groups": [],
                        "count": 0,
                        "hint": "Để tham gia lớp chưa kết nối, vui lòng nhập chính xác 100% mã lớp học tập ạ.",
                    },
                )
            return norm_result(True, item_id=str(grp.get("id") or ""), items=[grp], extra={"groups": [grp], "count": 1})

        if scope == "my" and eff_role in _STAFF_ROLES:
            res_lec, res_my = await asyncio.gather(
                http_json_with_status("GET", f"{base_url}/student/groups/lecturer", headers=headers, params={"lecturer_email": eff_email, "search": search_q, "sort": str(args.get("sort") or "pinned_updated")}, timeout=3.5),
                http_json_with_status("GET", f"{base_url}/student/groups/my", headers=headers, params={"student_email": eff_email}, timeout=3.5),
            )
            if not res_lec.get("ok") and not res_my.get("ok"):
                return norm_result(False, error=str(res_lec.get("error") or res_my.get("error") or "STUDY_GROUP_LIST_FAILED"))
            merged_by_id: Dict[str, Dict[str, Any]] = {}
            for src_res in (res_lec, res_my):
                if src_res.get("ok"):
                    for g_row in list((src_res.get("data") or {}).get("groups") or []):
                        if isinstance(g_row, dict):
                            key_id = str(g_row.get("id") or len(merged_by_id))
                            if key_id not in merged_by_id:
                                merged_by_id[key_id] = g_row
            items = list(merged_by_id.values())
            if search_q:
                items = [g for g in items if match_text_score(search_q, f"{g.get('name', '')} {g.get('subject', '')} {g.get('joinCode', '')}") > 0.0]
            items = items[:limit]
            first_id = str(items[0].get("id") or "") if items else ""
            return norm_result(True, item_id=first_id, items=items, extra={"groups": items, "count": len(items)})

        path_map = {
            "lecturer": ("/student/groups/lecturer", {"lecturer_email": eff_email, "search": search_q, "sort": str(args.get("sort") or "pinned_updated")}, "groups", "STUDY_GROUP_LIST_FAILED"),
            "my": ("/student/groups/my", {"student_email": eff_email}, "groups", "STUDY_GROUP_LIST_FAILED"),
            "alerts": ("/student/assignments/lecturer-alerts", {"lecturer_email": eff_email}, "alerts", "STUDY_ALERTS_FAILED"),
        }
        ep, qparams, data_key, err_code = path_map[scope]
        if scope == "lecturer" and args.get("archived") is not None:
            arch_b = parse_bool_arg(args.get("archived"), default=None)
            if arch_b is not None:
                qparams["archived"] = arch_b
        res = await http_json_with_status("GET", f"{base_url}{ep}", headers=headers, params=qparams, timeout=3.5)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or err_code))
        items = list((res.get("data") or {}).get(data_key) or [])
        if scope == "my" and search_q:
            items = [g for g in items if match_text_score(search_q, f"{g.get('name', '')} {g.get('subject', '')} {g.get('joinCode', '')}") > 0.0]
        items = items[:limit]
        id_key = "attemptId" if scope == "alerts" else "id"
        first_id = str(items[0].get(id_key) or "") if items and isinstance(items[0], dict) else ""
        return norm_result(True, item_id=first_id, items=items, extra={data_key: items, "count": len(items)})

    if scope in ("analytics", "live_monitor"):
        asg_id = str(args.get("assignmentId") or args.get("assignment_id") or "").strip()
        if not asg_id:
            return norm_result(False, error="MISSING_ASSIGNMENT_ID")
        ep_a = f"/student/assignments/{quote(asg_id, safe='')}/{'live-monitor' if scope == 'live_monitor' else 'analytics'}"
        res = await http_json_with_status("GET", f"{base_url}{ep_a}", headers=headers, timeout=4.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=asg_id, error=str(res.get("error") or f"{scope.upper()}_FAILED"))
        d = res["data"]
        if scope == "live_monitor":
            studs = list(d.get("students") or [])[:limit]
            return norm_result(True, item_id=asg_id, items=studs, extra={"liveMonitor": d, "summary": d.get("summary"), "assignment": d.get("assignment"), "students": studs})
        subs = list(d.get("submissions") or [])[:limit]
        return norm_result(True, item_id=asg_id, items=subs, extra={"analytics": d, "summary": d.get("summary"), "topWrongQuestions": d.get("topWrongQuestions") or []})

    if scope == "attempt_review":
        att_id = str(args.get("attemptId") or args.get("attempt_id") or "").strip()
        if not att_id:
            return norm_result(False, error="MISSING_ATTEMPT_ID")
        v_role = "lecturer" if eff_role in _STAFF_ROLES else "student"
        res = await http_json_with_status("GET", f"{base_url}/student/attempts/{quote(att_id, safe='')}/review", headers=headers, params={"viewer_role": v_role}, timeout=4.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=att_id, error=str(res.get("error") or "ATTEMPT_REVIEW_FAILED"))
        rev = res["data"].get("review") or res["data"]
        rev_items = list((rev.get("items") if isinstance(rev, dict) else None) or [])[:limit]
        return norm_result(True, item_id=att_id, items=rev_items or ([rev] if isinstance(rev, dict) else []), extra={"review": rev})

    gid, _, amb_err = await _resolve_group_id_http(base_url, headers, eff_email, eff_role, gid, gname or search_q)
    if amb_err is not None:
        return amb_err
    if not gid:
        return norm_result(
            False,
            error="MISSING_GROUP_ID",
            extra={"hint": "Chưa xác định được lớp học tập cần tra cứu. Thầy/Cô vui lòng nêu rõ tên lớp học tập cần xem ạ."},
        )
    if qg_err := _guard_qgroup_id_for_study_tool(gid):
        return qg_err

    sub_map = {
        "members": (f"/student/groups/{quote(gid, safe='')}/members", None, "members", "MEMBERS_LIST_FAILED"),
        "announcements": (f"/student/groups/{quote(gid, safe='')}/announcements", None, "announcements", "ANNOUNCEMENTS_LIST_FAILED"),
        "assignments": (f"/student/assignments/group/{quote(gid, safe='')}", {"student_email": eff_email}, "assignments", "ASSIGNMENTS_LIST_FAILED"),
        "messages": (f"/student/groups/{quote(gid, safe='')}/messages", {"limit": limit}, "messages", "STUDY_MESSAGES_FAILED"),
    }
    ep, qparams, data_key, err_code = sub_map[scope]
    res = await http_json_with_status("GET", f"{base_url}{ep}", headers=headers, params=qparams, timeout=3.5)
    if not res.get("ok"):
        return norm_result(False, item_id=gid, error=str(res.get("error") or err_code))
    d = res.get("data") or {}
    items = list(d.get(data_key) or [])[:limit]
    extra_out: Dict[str, Any] = {data_key: items, "count": len(items)}
    if scope == "members" and d.get("lecturer"):
        extra_out["lecturer"] = d["lecturer"]
    return norm_result(True, item_id=gid, items=items, extra=extra_out)


async def exec_study_group_manage(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    """Quản trị Nhóm học tập & Giao bài (`studyGroup.manage`)."""
    prof, eff_uid, eff_email, eff_role, headers, user_name = await _resolve_actor(ctx)
    if not eff_email and eff_uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    raw_act = str(args.get("action") or args.get("operation") or args.get("op") or "").strip().lower()
    act_alias = {
        "create": "create_group", "update": "update_group", "delete": "delete_group", "join": "join_group",
        "leave": "leave_group", "create_assignment": "assign_exam",
        "toggle_assignment_close": "toggle_close_assignment", "close_assignment": "toggle_close_assignment",
        "reopen_assignment": "toggle_close_assignment", "create_announcement": "post_announcement",
        "approve_member": "member_action", "reject_member": "member_action", "remove_member": "member_action",
    }
    action = act_alias.get(raw_act, raw_act)
    valid_actions = {
        "create_group", "update_group", "delete_group", "join_group", "join_as_lecturer", "leave_group",
        "invite_lecturer", "member_action", "approve_all", "post_announcement", "assign_exam",
        "toggle_close_assignment", "delete_assignment", "send_message", "archive", "unarchive",
        "pin", "unpin", "regenerate_code", "lock_attempt", "grade_manual", "pin_message", "delete_message", "edit_message", "react_message",
    }
    if action not in valid_actions:
        return norm_result(False, error=f"UNSUPPORTED_STUDY_GROUP_ACTION:{raw_act}")

    base_url = student_service_url()
    scope = str(args.get("scope") or "single").strip().lower()
    if action in ("post_announcement", "send_message") and scope == "all_groups":
        list_ep = "/student/groups/lecturer" if eff_role in _STAFF_ROLES else "/student/groups/my"
        q_key = "lecturer_email" if eff_role in _STAFF_ROLES else "student_email"
        list_res = await http_json_with_status("GET", f"{base_url}{list_ep}", headers=headers, params={q_key: eff_email}, timeout=5.0)
        if not list_res.get("ok"):
            return norm_result(False, error=str(list_res.get("error") or "STUDY_GROUP_BROADCAST_FAILED"))
        all_grps = (list_res.get("data") or {}).get("groups") if isinstance(list_res.get("data"), dict) else []
        all_grps = [g for g in (all_grps or []) if isinstance(g, dict) and g.get("id") and not g.get("isArchived")]
        if not all_grps:
            return norm_result(False, error="STUDY_GROUP_BROADCAST_EMPTY")
        bc_title = str(args.get("title") or "Thông báo").strip()
        bc_body = str(args.get("content") or args.get("message") or args.get("text") or "").strip()
        if action == "send_message" and not bc_body:
            return norm_result(False, error="MISSING_MESSAGE_CONTENT")
        delivered, failed = [], []
        for g in all_grps:
            t_gid = str(g["id"])
            t_gname = str(g.get("name") or "").strip()
            if action == "post_announcement":
                ep_bc = f"/student/groups/{quote(t_gid, safe='')}/announcements"
                b_bc = {"author_email": eff_email, "author_name": user_name, "title": bc_title, "content": bc_body, "is_pinned": bool(parse_bool_arg(args.get("isPinned"), default=True))}
            else:
                ep_bc = f"/student/groups/{quote(t_gid, safe='')}/messages"
                b_bc = {"text": bc_body, "sender_name": user_name}
            r_bc = await http_json_with_status("POST", f"{base_url}{ep_bc}", headers=headers, json_body=b_bc, timeout=5.0)
            if r_bc.get("ok"):
                delivered.append({"id": t_gid, "name": t_gname})
            else:
                failed.append({"id": t_gid, "name": t_gname, "error": str(r_bc.get("error") or "")})
        if not delivered:
            return norm_result(False, error="STUDY_GROUP_BROADCAST_FAILED", extra={"failedGroups": failed})
        p_bc = {"action": action, "scope": "all_groups", "title": bc_title if action == "post_announcement" else "", "deliveredCount": len(delivered), "deliveredGroups": delivered, "failedGroups": failed, "alreadyExecutedByBackend": True}
        return _sg_v3_result("all_groups", f"{len(delivered)} lớp học tập", f"Gửi hàng loạt tới {len(delivered)} lớp học tập", p_bc, p_bc, extra=p_bc)

    gid = str(args.get("groupId") or args.get("group_id") or "").strip()
    gname = str(args.get("groupName") or args.get("name") or "").strip()

    if action == "create_group":
        if not gname:
            return norm_result(False, error="MISSING_GROUP_NAME")
        body = {
            "lecturer_id": eff_uid, "lecturer_email": eff_email, "lecturer_name": user_name, "name": gname,
            "subject": str(args.get("subject") or "Chung").strip(),
            "semester": str(args.get("semester") or "HK1 2026-2027").strip(),
            "description": str(args.get("description") or "").strip(),
            "join_policy": str(args.get("joinPolicy") or args.get("join_policy") or "auto").strip().lower(),
            "is_public": bool(parse_bool_arg(args.get("isPublic") if args.get("isPublic") is not None else args.get("is_public"), default=False)),
        }
        res = await http_json_with_status("POST", f"{base_url}/student/groups", headers=headers, json_body=body, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or "CREATE_STUDY_GROUP_FAILED"))
        grp = (res.get("data") or {}).get("group") if isinstance(res.get("data"), dict) else {}
        new_id = str((grp or {}).get("id") or "")
        params = {"action": "create_group", "groupId": new_id, "groupName": gname, "alreadyExecutedByBackend": True}
        return _sg_v3_result(new_id, gname, f"Tạo nhóm học tập {gname}", params, {**params, "group": grp}, extra={"group": grp})

    if action in ("join_group", "join_as_lecturer"):
        code = str(args.get("joinCode") or args.get("join_code") or args.get("code") or gid).strip()
        if not code:
            return norm_result(False, error="MISSING_JOIN_CODE")
        is_staff = action == "join_as_lecturer" or eff_role in _STAFF_ROLES
        ep = "/student/groups/join-as-lecturer" if is_staff else "/student/groups/join"
        body = {"join_code": code, ("lecturer_id" if is_staff else "student_id"): eff_uid, ("lecturer_email" if is_staff else "student_email"): eff_email, ("lecturer_name" if is_staff else "student_name"): user_name}
        res = await http_json_with_status("POST", f"{base_url}{ep}", headers=headers, json_body=body, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or "JOIN_STUDY_GROUP_FAILED"))
        grp = (res.get("data") or {}).get("group") if isinstance(res.get("data"), dict) else {}
        res_gid, res_name = str((grp or {}).get("id") or gid or code), str((grp or {}).get("name") or gname or gid or code)
        params = {"action": action, "groupId": res_gid, "groupName": res_name, "alreadyExecutedByBackend": True}
        return _sg_v3_result(res_gid, res_name, f"Tham gia nhóm học tập {res_name}", params, {**params, "group": grp}, extra={"group": grp})

    if action in ("lock_attempt", "grade_manual"):
        return await _exec_attempt_action(action, args, base_url, headers, gid)

    if action in ("toggle_close_assignment", "delete_assignment"):
        asg_id = str(args.get("assignmentId") or args.get("assignment_id") or "").strip()
        if not asg_id:
            return norm_result(False, error="MISSING_ASSIGNMENT_ID")
        if action == "delete_assignment":
            res = await http_json_with_status("DELETE", f"{base_url}/student/assignments/{quote(asg_id, safe='')}", headers=headers, timeout=5.0)
            if not res.get("ok"):
                return norm_result(False, item_id=asg_id, error=str(res.get("error") or "DELETE_ASSIGNMENT_FAILED"))
            params = {"action": "delete_assignment", "assignmentId": asg_id, "groupId": gid, "alreadyExecutedByBackend": True}
            return _sg_v3_result(asg_id, asg_id, f"Xóa bài giao {asg_id}", params, params)
        toggle_act = "reopen" if str(args.get("toggleAction") or ("reopen" if raw_act == "reopen_assignment" else "close")).strip().lower() == "reopen" else "close"
        res = await http_json_with_status("POST", f"{base_url}/student/assignments/{quote(asg_id, safe='')}/toggle-close", headers=headers, json_body={"action": toggle_act}, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, item_id=asg_id, error=str(res.get("error") or "TOGGLE_ASSIGNMENT_FAILED"))
        params = {"action": "toggle_close_assignment", "assignmentId": asg_id, "toggleAction": toggle_act, "groupId": gid, "alreadyExecutedByBackend": True}
        return _sg_v3_result(asg_id, asg_id, f"{'Mở lại' if toggle_act == 'reopen' else 'Đóng'} bài giao", params, {**params, **(res.get("data") or {})})

    gid, gname, amb_err = await _resolve_group_id_http(base_url, headers, eff_email, eff_role, gid, gname)
    if amb_err is not None:
        return amb_err
    if not gid:
        return norm_result(
            False,
            error="MISSING_GROUP_ID",
            extra={"hint": "Chưa xác định được lớp học tập cần thao tác. Thầy/Cô vui lòng nêu rõ tên lớp học tập hoặc cho biết nếu muốn xử lý lời mời kết bạn trên Q-Group ạ."},
        )
    if qg_err := _guard_qgroup_id_for_study_tool(gid):
        return qg_err

    if action in ("pin_message", "delete_message", "edit_message", "react_message"):
        return await _exec_study_msg_action(action, args, base_url, headers, gid, gname)

    if action in ("update_group", "archive", "unarchive", "pin", "unpin", "regenerate_code"):
        body = {dk: str(args.get(sk)).strip() for sk, dk in (("name", "name"), ("subject", "subject"), ("semester", "semester"), ("description", "description"), ("joinPolicy", "join_policy"), ("join_policy", "join_policy")) if args.get(sk) is not None and str(args.get(sk)).strip() != ""}
        for sk, dk in (("isPublic", "is_public"), ("isPinned", "is_pinned"), ("isArchived", "is_archived"), ("regenerateCode", "regenerate_code")):
            raw_v = args.get(sk) if args.get(sk) is not None else args.get(dk)
            if raw_v is not None and (bval := parse_bool_arg(raw_v, default=None)) is not None:
                body[dk] = bval
        if action in ("archive", "unarchive"):
            body["is_archived"] = action == "archive"
        if action in ("pin", "unpin"):
            body["is_pinned"] = action == "pin"
        if action == "regenerate_code":
            body["regenerate_code"] = True
        if not body:
            return norm_result(False, item_id=gid, error="MISSING_UPDATE_FIELDS")
        res = await http_json_with_status("PUT", f"{base_url}/student/groups/{quote(gid, safe='')}", headers=headers, json_body=body, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, item_id=gid, error=str(res.get("error") or "UPDATE_STUDY_GROUP_FAILED"))
        grp = (res.get("data") or {}).get("group") if isinstance(res.get("data"), dict) else {}
        params = {"action": action, "groupId": gid, "groupName": gname, **body, "alreadyExecutedByBackend": True}
        return _sg_v3_result(gid, gname, f"Cập nhật nhóm học tập {gname}", params, {**params, "group": grp}, extra={"group": grp})

    if action == "delete_group":
        res = await http_json_with_status("DELETE", f"{base_url}/student/groups/{quote(gid, safe='')}", headers=headers, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, item_id=gid, error=str(res.get("error") or "DELETE_STUDY_GROUP_FAILED"))
        try:
            await http_json_with_status("DELETE", f"{document_service_url()}/qgroups/{quote(gid, safe='')}", headers=headers, timeout=3.0)
        except Exception:
            pass
        p = {"action": "delete_group", "groupId": gid, "groupName": gname, "deletedGroupId": gid, "alreadyExecutedByBackend": True}
        return _sg_v3_result(gid, gname, f"Xóa nhóm học tập {gname}", p, {**p, "deleted": True, "deletedGroupId": gid})

    if action in ("leave_group", "invite_lecturer", "post_announcement", "send_message"):
        if action == "leave_group":
            ep, req_b, err_k, lbl, extra_p = f"/student/groups/{quote(gid, safe='')}/leave", {}, "LEAVE_STUDY_GROUP_FAILED", f"Rời nhóm học tập {gname}", {}
        elif action == "invite_lecturer":
            if eff_role not in _STAFF_ROLES:
                return norm_result(
                    False,
                    item_id=gid,
                    error="STUDY_GROUP_STAFF_REQUIRED",
                    extra={"hint": "Chỉ giảng viên, trưởng bộ môn hoặc quản trị viên mới có quyền mời đồng giảng dạy."},
                )
            raw_lec_em = str(args.get("lecturerEmail") or args.get("lecturer_email") or args.get("targetEmail") or args.get("email") or "").strip().lower()
            lec_name = str(args.get("lecturerName") or args.get("lecturer_name") or args.get("targetName") or args.get("name") or "").strip()
            lec_em = raw_lec_em if "@" in raw_lec_em else ""
            lookup_q = lec_name or (raw_lec_em if raw_lec_em and "@" not in raw_lec_em else "")
            empty_ent: Dict[str, List[Dict[str, Any]]] = {"friends": [], "channels": []}
            empty_reqs: Dict[str, List[Dict[str, Any]]] = {"incomingFriendRequests": [], "outgoingFriendRequests": []}
            if not lec_em and lookup_q:
                cands = await search_lecturers_async(lookup_q, eff_email, empty_ent, empty_reqs, 10, ctx)
                staff_cands = [c for c in cands if str(c.get("role") or "").lower() != "student"]
                student_cands = [c for c in cands if str(c.get("role") or "").lower() == "student"]
                if not staff_cands and student_cands:
                    return norm_result(
                        False,
                        item_id=gid,
                        error="CANNOT_INVITE_STUDENT_AS_LECTURER",
                        extra={"hint": f"Tài khoản '{lookup_q}' có vai trò sinh viên nên không thể mời làm giảng viên đồng giảng dạy."},
                    )
                if not staff_cands:
                    return norm_result(
                        False,
                        item_id=gid,
                        error="LECTURER_NOT_FOUND",
                        extra={"hint": f"Không tìm thấy giảng viên nào khớp với '{lookup_q}' trong danh bạ hệ thống."},
                    )
                if len(staff_cands) > 1:
                    exact_staff = [c for c in staff_cands if match_text_score(lookup_q, str(c.get("fullName") or "")) >= 0.95]
                    if len(exact_staff) == 1:
                        staff_cands = exact_staff
                    else:
                        return norm_result(
                            False,
                            item_id=gid,
                            error="AMBIGUOUS_LECTURER",
                            extra={
                                "candidates": [
                                    {"email": c.get("email"), "fullName": c.get("fullName"), "department": c.get("department", "")}
                                    for c in staff_cands[:6]
                                ],
                                "hint": f"Có {len(staff_cands)} giảng viên khớp '{lookup_q}'. Thầy/Cô vui lòng nêu rõ họ tên đầy đủ hoặc email giảng viên cần mời ạ.",
                            },
                        )
                lec_em = str(staff_cands[0].get("email") or "").strip().lower()
                lec_name = str(staff_cands[0].get("fullName") or lec_name).strip()
            elif lec_em:
                em_cands = await search_lecturers_async(lec_em, eff_email, empty_ent, empty_reqs, 5, ctx)
                exact_em = next((c for c in em_cands if str(c.get("email") or "").strip().lower() == lec_em), None)
                if exact_em and str(exact_em.get("role") or "").lower() == "student":
                    return norm_result(
                        False,
                        item_id=gid,
                        error="CANNOT_INVITE_STUDENT_AS_LECTURER",
                        extra={"hint": f"Tài khoản {lec_em} có vai trò sinh viên, không thể mời làm giảng viên đồng giảng dạy."},
                    )
                if exact_em and not lec_name:
                    lec_name = str(exact_em.get("fullName") or "").strip()
            if not lec_em:
                return norm_result(
                    False,
                    item_id=gid,
                    error="LECTURER_NOT_FOUND",
                    extra={"hint": "Chưa xác định được giảng viên cần mời. Vui lòng cung cấp họ tên hoặc email giảng viên."},
                )
            ep, req_b, err_k, lbl, extra_p = (
                f"/student/groups/{quote(gid, safe='')}/invite-lecturer",
                {"lecturer_email": lec_em, "lecturer_name": lec_name},
                "INVITE_LECTURER_FAILED",
                f"Mời giảng viên {lec_name or lec_em} vào nhóm {gname}",
                {"lecturerEmail": lec_em, "lecturerName": lec_name},
            )
        elif action == "post_announcement":
            title = str(args.get("title") or "").strip()
            if not title:
                return norm_result(False, item_id=gid, error="MISSING_ANNOUNCEMENT_TITLE")
            ep, req_b, err_k, lbl, extra_p = f"/student/groups/{quote(gid, safe='')}/announcements", {"author_email": eff_email, "author_name": user_name, "title": title, "content": str(args.get("content") or args.get("message") or "").strip(), "is_pinned": bool(parse_bool_arg(args.get("isPinned"), default=True))}, "CREATE_ANNOUNCEMENT_FAILED", f"Đăng thông báo lên {gname}", {"title": title}
        else:
            txt = str(args.get("message") or args.get("text") or args.get("content") or "").strip()
            if not txt:
                return norm_result(False, item_id=gid, error="MISSING_MESSAGE_CONTENT")
            ep, req_b, err_k, lbl, extra_p = f"/student/groups/{quote(gid, safe='')}/messages", {"text": txt, "sender_name": user_name}, "SEND_STUDY_MESSAGE_FAILED", f"Gửi tin nhắn vào nhóm {gname}", {"text": txt}
        res = await http_json_with_status("POST", f"{base_url}{ep}", headers=headers, json_body=req_b, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, item_id=gid, error=str(res.get("error") or err_k))
        rid = str((res.get("data") or {}).get("id") or "") if action == "post_announcement" and isinstance(res.get("data"), dict) else ""
        if rid:
            extra_p["announcementId"] = rid
        p = {"action": action, "groupId": gid, "groupName": gname, **extra_p, "alreadyExecutedByBackend": True}
        return _sg_v3_result(rid or gid, gname, lbl, p, p)

    if action in ("member_action", "approve_all"):
        m_act = "approve_all" if action == "approve_all" else str(args.get("memberAction") or raw_act.replace("_member", "")).strip().lower()
        if m_act not in ("approve", "reject", "remove", "approve_all"):
            return norm_result(False, item_id=gid, error=f"INVALID_MEMBER_ACTION:{m_act}")
        if m_act == "approve_all":
            mid = "all"
        else:
            mid, mem_amb_err = await _resolve_member_id_http(base_url, headers, gid, args)
            if mem_amb_err is not None:
                return mem_amb_err
        if not mid:
            return norm_result(False, item_id=gid, error="MISSING_MEMBER_ID")
        res = await http_json_with_status("POST", f"{base_url}/student/groups/{quote(gid, safe='')}/members/{quote(mid, safe='')}/action", headers=headers, json_body={"action": m_act}, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, item_id=gid, error=str(res.get("error") or "MEMBER_ACTION_FAILED"))
        p = {"action": action, "groupId": gid, "memberId": mid, "memberAction": m_act, "alreadyExecutedByBackend": True}
        return _sg_v3_result(gid, gname, f"Cập nhật thành viên nhóm {gname} ({m_act})", p, {**p, **(res.get("data") or {})})

    ex_id, ex_title = str(args.get("examId") or args.get("exam_id") or "").strip(), str(args.get("examTitle") or args.get("exam_title") or "").strip()
    loaded = await load_saved_exam_questions_async(prof, ex_id, ex_title, False, ctx, http_get_fn=http_get_json)
    ex_row = loaded.get("exam") if isinstance(loaded, dict) else None
    ex_qs = normalize_questions_for_export(loaded.get("questions") or []) if isinstance(loaded, dict) else []
    if not ex_row or not ex_qs:
        return norm_result(False, item_id=gid, error="EXAM_NOT_FOUND")
    asg_title = str(args.get("title") or ex_row.get("title") or "Bài ôn tập").strip()
    dur, _ = parse_bounded_int(args.get("durationMinutes") or args.get("duration_minutes"), 30, min_val=1, max_val=300, clamp=True)
    max_att, _ = parse_bounded_int(args.get("maxAttempts") or args.get("max_attempts"), 0, min_val=0, max_val=50, clamp=True)
    body = {
        "group_ids": [gid], "lecturer_email": eff_email, "exam_id": str(ex_row.get("id") or ex_id), "title": asg_title,
        "mode": "mock_exam" if str(args.get("mode") or "practice").strip().lower() in ("mock_exam", "exam") else "practice",
        "questions": ex_qs, "open_at": args.get("openAt") or args.get("open_at"), "close_at": args.get("closeAt") or args.get("close_at"),
        "duration_minutes": dur or 30, "max_attempts": max_att or 0,
        "shuffle_questions": bool(parse_bool_arg(args.get("shuffleQuestions"), default=True)),
        "shuffle_options": bool(parse_bool_arg(args.get("shuffleOptions"), default=False)),
        "result_policy": str(args.get("resultPolicy") or "after_submit").strip(),
        "essay_grading_mode": str(args.get("essayGradingMode") or "ai").strip().lower(),
        "allow_ai_hint": bool(parse_bool_arg(args.get("allowAiHint"), default=True)),
    }
    res = await http_json_with_status("POST", f"{base_url}/student/assignments", headers=headers, json_body=body, timeout=8.0)
    if not res.get("ok"):
        return norm_result(False, item_id=gid, error=str(res.get("error") or "ASSIGN_EXAM_FAILED"))
    created = ((res.get("data") or {}).get("assignments") or []) if isinstance(res.get("data"), dict) else []
    asg_id = str(created[0].get("id") or "") if created and isinstance(created[0], dict) else ""
    params = {"action": "assign_exam", "groupId": gid, "groupName": gname, "assignmentId": asg_id, "examId": body["exam_id"], "title": asg_title, "alreadyExecutedByBackend": True}
    return _sg_v3_result(asg_id or gid, gname, f"Giao bài '{asg_title}' cho nhóm {gname}", params, {**params, "assignments": created}, extra={"assignments": created})
