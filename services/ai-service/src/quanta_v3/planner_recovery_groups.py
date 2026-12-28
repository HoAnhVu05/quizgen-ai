# -*- coding: utf-8 -*-
"""Ambiguous group clarify completion and round-2 write guard."""
from __future__ import annotations
import asyncio, json, time
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Sequence, Tuple
from uuid import uuid4
from google.genai import types
from .planner_recovery_clarify import make_step_trace_entry, normalize_clarify_options


def _extract_group_candidates_from_outputs(step_outputs: Dict[str, Any]) -> List[Dict[str, str]]:
    """Trích xuất danh sách ứng viên nhóm thật (`Lớp học tập` / `Nhóm Q-Group`) đã khử trùng lặp."""
    cands: List[Dict[str, str]] = []
    seen_ids = set()
    for out in (step_outputs or {}).values():
        if not isinstance(out, dict) or not out.get("ok"):
            continue
        if isinstance(out.get("groups"), list) or isinstance(out.get("studyGroups"), list):
            for g in (out.get("groups") or out.get("studyGroups") or []):
                if isinstance(g, dict):
                    gid = str(g.get("id") or "").strip()
                    gname = str(g.get("name") or gid).strip()
                    if gid and gid not in seen_ids:
                        seen_ids.add(gid)
                        cands.append({"id": gid, "name": gname, "kind": "Lớp học tập"})
        if isinstance(out.get("channels"), list):
            for ch in out.get("channels") or []:
                if isinstance(ch, dict):
                    cid = str(ch.get("id") or "").strip()
                    cname = str(ch.get("name") or cid).strip()
                    if cid and cid not in seen_ids:
                        seen_ids.add(cid)
                        cands.append({"id": cid, "name": cname, "kind": "Nhóm Q-Group"})
        if not out.get("groups") and not out.get("channels") and isinstance(out.get("items"), list):
            for it in out.get("items") or []:
                if not isinstance(it, dict):
                    continue
                iid = str(it.get("id") or "").strip()
                iname = str(it.get("name") or "").strip()
                if not iid or not iname or iid in seen_ids:
                    continue
                if iid.startswith(("sgrp-", "sg-")) or it.get("joinCode"):
                    seen_ids.add(iid)
                    cands.append({"id": iid, "name": iname, "kind": "Lớp học tập"})
                elif iid.startswith(("qg-", "qgrp-")) or it.get("entityType") == "channel":
                    seen_ids.add(iid)
                    cands.append({"id": iid, "name": iname, "kind": "Nhóm Q-Group"})
    return cands


def _pick_balanced_group_options(cands: Sequence[Dict[str, str]], max_opts: int = 4) -> List[Dict[str, str]]:
    """Chọn tối đa `max_opts` lựa chọn cân bằng giữa cả `Lớp học tập` và `Nhóm Q-Group`."""
    picked: List[Dict[str, str]] = []
    for k_lbl in ("Lớp học tập", "Nhóm Q-Group"):
        for c in cands:
            if c["kind"] == k_lbl and c not in picked and len(picked) < max_opts:
                picked.append(c)
                break
    for c in cands:
        if c not in picked and len(picked) < max_opts:
            picked.append(c)
    return picked


def _build_group_clarify_options_payload(picked: Sequence[Dict[str, str]]) -> List[Dict[str, Any]]:
    return [
        {
            "id": c["id"],
            "label": f"{c['name']} ({c['kind']})",
            "replyText": f"Chọn {c['name']} ({c['kind']})",
            "subtitle": c["kind"],
        }
        for c in picked
    ]


async def complete_group_clarify_options(
    plan_obj: Dict[str, Any],
    read_res: Any,
    ctx: Optional[Dict[str, Any]],
    *,
    pending_tool: str = "",
    message: str = "",
    execute_tool_fn: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Tự đọc bổ sung cả hai loại nhóm (`qgroup.findContacts` & `studyGroup.list`) trước khi hỏi clarify."""
    base_plan = dict(plan_obj or {})
    if base_plan.get("_groupClarifyCompleted"):
        return {"planObj": base_plan, "readRes": read_res, "candidates": [], "singleCandidate": None}

    read_steps = list(getattr(read_res, "stepsExecuted", None) or []) if read_res is not None else []
    read_outputs = dict(getattr(read_res, "stepOutputs", None) or {}) if read_res is not None else {}
    read_tools = {str(s.get("tool") or "").strip() for s in read_steps if isinstance(s, dict)}
    eff_pending = str(pending_tool or base_plan.get("pendingTool") or "").strip()

    q_txt = str(plan_obj.get("question") or "").strip()
    try:
        from .group_and_workflow_guard import is_clarify_question_compatible_with_groups
    except ImportError:
        from src.quanta_v3.group_and_workflow_guard import is_clarify_question_compatible_with_groups

    if q_txt:
        base_plan["question"] = q_txt

    # B2: Chỉ bỏ qua hoàn thiện nhóm khi không có read_tools nhóm và pendingTool không phải nhóm, hoặc missingSlots rõ ràng khác nhóm
    eff_slots = base_plan.get("missingSlots") if isinstance(base_plan.get("missingSlots"), list) else None
    has_group_reads = bool(read_tools & {"studyGroup.list", "qgroup.findContacts"})
    if not is_clarify_question_compatible_with_groups(q_txt, pending_tool=eff_pending, missing_slots=eff_slots) and (not has_group_reads or eff_slots):
        base_plan["_groupClarifyCompleted"] = True
        return {"planObj": base_plan, "readRes": read_res, "candidates": [], "singleCandidate": None}

    group_write_tools = {"qgroup.sendMessage", "qgroup.chatManage", "qgroup.group", "studyGroup.manage"}
    triggered = (
        eff_pending in group_write_tools
        or "studyGroup.list" in read_tools
        or "qgroup.findContacts" in read_tools
    )
    if not triggered:
        return {"planObj": base_plan, "readRes": read_res, "candidates": [], "singleCandidate": None}

    has_qg_read = "qgroup.findContacts" in read_tools
    has_sg_read = "studyGroup.list" in read_tools
    eff_exec = execute_tool_fn
    if eff_exec is None and (not has_qg_read or not has_sg_read):
        try:
            from .tools_catalog import execute_v3_tool
        except ImportError:
            from src.quanta_v3.tools_catalog import execute_v3_tool
        eff_exec = execute_v3_tool

    safe_ctx = ctx if isinstance(ctx, dict) else {}
    role = str(safe_ctx.get("userRole") or safe_ctx.get("role") or "lecturer").strip().lower()
    if eff_exec is not None:
        if not has_qg_read:
            try:
                qg_out = await eff_exec("qgroup.findContacts", {"kind": "channels", "limit": 20}, safe_ctx, message)
            except Exception:
                qg_out = {"ok": False, "error": "READ_FAILED"}
            if isinstance(qg_out, dict):
                read_outputs["auto_qg_read"] = qg_out
                read_steps.append(make_step_trace_entry("auto_qg_read", "qgroup.findContacts", {"kind": "channels", "limit": 20}, qg_out))
        if not has_sg_read:
            sg_args = {"scope": "my" if role == "student" else "lecturer", "limit": 20}
            try:
                sg_out = await eff_exec("studyGroup.list", sg_args, safe_ctx, message)
            except Exception:
                sg_out = {"ok": False, "error": "READ_FAILED"}
            if isinstance(sg_out, dict):
                read_outputs["auto_sg_read"] = sg_out
                read_steps.append(make_step_trace_entry("auto_sg_read", "studyGroup.list", sg_args, sg_out))

    try:
        from .plan_executor import ExecutionResult
    except ImportError:
        from src.quanta_v3.plan_executor import ExecutionResult
    updated_read_res = ExecutionResult(
        ok=True,
        status="completed",
        stepsExecuted=read_steps,
        stepOutputs=read_outputs,
        actions=list(getattr(read_res, "actions", None) or []) if read_res is not None else [],
        v3Commands=list(getattr(read_res, "v3Commands", None) or []) if read_res is not None else [],
        ragSources=list(getattr(read_res, "ragSources", None) or []) if read_res is not None else [],
    )

    cands = _extract_group_candidates_from_outputs(read_outputs)
    base_plan["_groupClarifyCompleted"] = True
    if len(cands) == 1:
        return {"planObj": base_plan, "readRes": updated_read_res, "candidates": cands, "singleCandidate": cands[0]}
    if len(cands) < 2:
        return {"planObj": base_plan, "readRes": updated_read_res, "candidates": cands, "singleCandidate": None}

    raw_opts = base_plan.get("options") if isinstance(base_plan.get("options"), list) else []
    valid_raw_opts = [o for o in raw_opts if (isinstance(o, dict) and str(o.get("label") or "").strip()) or (isinstance(o, str) and o.strip())]
    cand_kinds = {c["kind"] for c in cands}
    opts_blob = json.dumps(valid_raw_opts, ensure_ascii=False).lower()
    covers_qg = ("nhóm q-group" in opts_blob) or ("q-group" in opts_blob) or ("qg-" in opts_blob)
    covers_sg = ("lớp học tập" in opts_blob) or ("sgrp-" in opts_blob) or ("sg-" in opts_blob)
    missing_kind_coverage = (
        ("Nhóm Q-Group" in cand_kinds and not covers_qg)
        or ("Lớp học tập" in cand_kinds and not covers_sg)
    )
    if len(valid_raw_opts) < 2 or missing_kind_coverage:
        picked = _pick_balanced_group_options(cands, max_opts=4)
        base_plan["options"] = _build_group_clarify_options_payload(picked)
        q_txt = str(base_plan.get("question") or "").strip()
        q_low = q_txt.lower()
        misleading_q = (
            not q_txt
            or "chưa có lớp học tập" in q_low
            or (len(cand_kinds) == 2 and ("lớp học tập" in q_low) != ("q-group" in q_low))
        )
        if misleading_q:
            base_plan["question"] = "Dạ hệ thống tìm thấy nhiều nhóm và lớp học tập. Thầy/Cô muốn chọn mục nào bên dưới ạ?"

    return {"planObj": base_plan, "readRes": updated_read_res, "candidates": cands, "singleCandidate": None}


async def maybe_resolve_group_clarify(
    ctrl_mode: str,
    plan_obj: Any,
    read_res: Any,
    ctx: Dict[str, Any],
    message: str,
    *,
    generator: Any,
    planner_sys: str,
    planner_contents: List[Any],
    planner_tools: List[types.Tool],
    executor: Any,
    snapshot: Dict[str, Any],
    token_tally: Dict[str, int],
    executed_plan: List[Dict[str, Any]],
    status_callback: Any,
    bridge: Any,
    turn_deadline: Optional[float],
    is_sim_llm: bool,
) -> Tuple[str, Any, Any]:
    """Làm giàu lựa chọn clarify nhóm từ dữ liệu thật; nếu chỉ còn 1 ứng viên thì tiếp tục lập kế hoạch."""
    if ctrl_mode != "clarify":
        return ctrl_mode, plan_obj, read_res
    comp = await complete_group_clarify_options(
        plan_obj or {}, read_res, ctx, pending_tool=str((plan_obj or {}).get("pendingTool") or ""), message=message
    )
    eff_plan = comp["planObj"]
    eff_read_res = comp["readRes"]
    single = comp["singleCandidate"]
    if single is None:
        return "clarify", eff_plan, eff_read_res

    pending_tool = str(eff_plan.get("pendingTool") or "").strip()
    draft_args = eff_plan.get("draftArgs") if isinstance(eff_plan.get("draftArgs"), dict) else None
    if pending_tool and draft_args is not None:
        id_key = "groupId" if pending_tool == "studyGroup.manage" else "targetId"
        step_args = {**draft_args, id_key: single["id"]}
        if pending_tool == "studyGroup.manage":
            step_args.setdefault("groupName", single["name"])
        else:
            step_args.setdefault("targetName", single["name"])
        return "plan", {"mode": "plan", "steps": [{"id": "s_auto_group", "tool": pending_tool, "args": step_args}]}, eff_read_res

    if is_sim_llm or (turn_deadline is not None and (turn_deadline - time.monotonic()) <= 4.0):
        return "clarify", eff_plan, eff_read_res

    try:
        from .planner_tool_calling import run_planner_phase1_loop
    except ImportError:
        from src.quanta_v3.planner_tool_calling import run_planner_phase1_loop
    follow_contents = list(planner_contents) + [
        types.Content(
            role="user",
            parts=[
                types.Part(
                    text=(
                        f"DỮ LIỆU THẬT CHỈ CÓ DUY NHẤT 1 NHÓM KHẢ DỤNG: "
                        f"{json.dumps(single, ensure_ascii=False)}. "
                        "Không hỏi lại nữa, hãy gọi công cụ thực thi phù hợp cho đúng đối tượng duy nhất này."
                    )
                )
            ],
        )
    ]
    rec_mode, rec_plan, rec_read = "", None, eff_read_res
    async for ev in run_planner_phase1_loop(
        generator=generator, planner_sys=planner_sys, base_contents=follow_contents, planner_tools=planner_tools,
        executor=executor, snapshot=snapshot, ctx=ctx, message=message, token_tally=token_tally,
        sim_plan_fn=None, executed_plan=executed_plan, status_callback=status_callback, bridge=bridge,
        turn_deadline=turn_deadline, initial_read_res=eff_read_res, thinking_budget=256, thinking_level="low",
    ):
        if ev.get("type") == "_phase1_done":
            rec_mode = str(ev.get("mode") or "")
            rec_plan = ev.get("plan")
            if ev.get("readRes") is not None:
                rec_read = ev["readRes"]
    if rec_mode == "plan" and isinstance(rec_plan, dict):
        return "plan", rec_plan, rec_read
    return "clarify", eff_plan, eff_read_res


def guard_ambiguous_round2_write(
    batch_steps: Sequence[Dict[str, Any]],
    accum_outputs: Dict[str, Any],
    user_message: str,
) -> Optional[Dict[str, Any]]:
    """Chặn Planner vòng 2 tự bốc cứng ID đầu tiên (vd `sg-1`) khi kết quả đọc có >= 2 nhóm ứng viên chưa được user chỉ rõ."""
    if not batch_steps or not isinstance(accum_outputs, dict) or not accum_outputs:
        return None
    target_write = None
    for st in batch_steps:
        if not isinstance(st, dict):
            continue
        tn = str(st.get("tool") or "").strip()
        ta = st.get("args") if isinstance(st.get("args"), dict) else {}
        if tn == "studyGroup.manage" and str(ta.get("scope") or "single").strip().lower() == "all_groups":
            return None
        if tn == "studyGroup.manage" and str(ta.get("action") or "").strip().lower() in ("post_announcement", "send_message", "assign_exam"):
            gid = str(ta.get("groupId") or ta.get("group_id") or "").strip()
            if gid and "$" not in gid:
                target_write = (tn, gid, str(ta.get("groupName") or "").strip())
                break
        if tn == "qgroup.sendMessage" and str(ta.get("scope") or "single").strip().lower() == "single":
            tid = str(ta.get("targetId") or ta.get("groupId") or "").strip()
            if tid and "$" not in tid:
                target_write = (tn, tid, str(ta.get("targetName") or "").strip())
                break
    if target_write is None:
        return None

    cands = _extract_group_candidates_from_outputs(accum_outputs)
    if len(cands) < 2:
        return None

    try:
        from .executors.common import match_text_score
    except ImportError:
        from src.quanta_v3.executors.common import match_text_score

    _, chosen_id, chosen_name = target_write
    msg_low = (user_message or "").lower()
    if chosen_id.lower() in msg_low:
        return None
    scored = sorted(
        [(match_text_score(c["name"], user_message), c) for c in cands],
        key=lambda x: x[0],
        reverse=True,
    )
    top_score, top_cand = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0.0
    if top_score >= 0.45 and top_score > second_score + 0.15 and top_cand["id"] == chosen_id:
        return None

    picked = _pick_balanced_group_options(cands, max_opts=4)
    return {
        "mode": "clarify",
        "question": "Dạ hệ thống tìm thấy nhiều nhóm có thể gửi thông báo. Thầy/Cô muốn gửi vào nhóm nào ạ?",
        "options": _build_group_clarify_options_payload(picked),
    }
