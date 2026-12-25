# -*- coding: utf-8 -*-
"""
Quanta v3 — Planner Recovery & Clarify-Intent Session Helpers (`planner_recovery.py`):
- Đóng gói (`pack_clarify_session`) và giải nén (`unpack_clarify_resume` / `restore_clarify_resume_state`)
  trạng thái phiên `clarify_intent` lưu trong `FlowSessionStore` để giữ `orchestrator.py` và
  `planner_prompt.py` gọn dưới 400 dòng.
- Bảo toàn thông tin ngữ cảnh lượt hỏi gốc (`originalQuery`, `read_res` đã đọc, `routeInfo`,
  `chatAttachments`, `pendingTool`, `missingSlots`, `draftArgs`, `currentScreen`) qua Pause/Resume.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Sequence, Tuple
from uuid import uuid4

from google.genai import types

DEFAULT_CLARIFY_QUESTION = (
    "Dạ Thầy/Cô vui lòng cho em biết thêm nội dung cụ thể muốn thực hiện để em thao tác chính xác ạ."
)


def normalize_clarify_options(raw_options: Any, max_options: int = 4) -> List[Dict[str, Any]]:
    """Chuẩn hóa danh sách option chips cho lượt `mode: clarify` thành định dạng `disambiguation_choices`."""
    if not isinstance(raw_options, list):
        return []
    formatted: List[Dict[str, Any]] = []
    cap = max(1, int(max_options or 4))
    for opt_i, opt in enumerate(raw_options[:cap]):
        opt_label = str(opt.get("label") if isinstance(opt, dict) else (opt or "")).strip()
        if not opt_label:
            continue
        opt_reply = str(opt.get("replyText") or opt_label).strip() if isinstance(opt, dict) else opt_label
        opt_sub = str(opt.get("subtitle") or "").strip() if isinstance(opt, dict) else ""
        opt_entity_id = str(opt.get("id") or "").strip() if isinstance(opt, dict) else ""
        opt_id = f"clarify-opt-{opt_i + 1}"
        raw_payload: Dict[str, Any] = {
            "id": opt_id,
            "label": opt_label,
            "replyText": opt_reply,
        }
        if opt_entity_id and opt_entity_id != opt_id:
            raw_payload["entityId"] = opt_entity_id
        formatted.append(
            {
                "index": len(formatted) + 1,
                "id": opt_id,
                "label": opt_label,
                "subtitle": opt_sub,
                "email": "",
                "entityType": "clarify_intent",
                "raw": raw_payload,
            }
        )
    return formatted


def pack_clarify_session(
    session_id: str,
    user_key: str,
    original_query: str,
    question: str,
    choices: List[Dict[str, Any]],
    *,
    pending_tool: str = "",
    missing_slots: Optional[List[str]] = None,
    draft_args: Optional[Dict[str, Any]] = None,
    current_screen: str = "",
    read_res: Any = None,
    route_info: Optional[Dict[str, Any]] = None,
    ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Đóng gói payload phiên `PAUSED` cho `clarify_intent` sẵn sàng ghi vào `FlowSessionStore`."""
    clean_slots = [str(s).strip() for s in (missing_slots or []) if str(s).strip()]
    clean_draft = dict(draft_args) if isinstance(draft_args, dict) else {}
    ctx_map = ctx if isinstance(ctx, dict) else {}
    eff_screen = str(ctx_map.get("currentScreen") or current_screen or "").strip()
    raw_atts = ctx_map.get("_chatAttachments") or ctx_map.get("chatAttachments") or []
    saved_atts = [dict(a) for a in raw_atts[:5] if isinstance(a, dict)] if isinstance(raw_atts, list) else []
    return {
        "sessionId": str(session_id or uuid4().hex[:16]).strip(),
        "userKey": (user_key or "anonymous").strip().lower(),
        "status": "PAUSED",
        "flowId": "",
        "originalQuery": (original_query or "").strip(),
        "clarifyQuestion": (question or "").strip() or DEFAULT_CLARIFY_QUESTION,
        "pausedStepId": "clarify",
        "entityType": "clarify_intent",
        "choices": list(choices or []),
        "pendingTool": str(pending_tool or "").strip(),
        "missingSlots": clean_slots,
        "draftArgs": clean_draft,
        "currentScreen": eff_screen,
        "routeInfo": dict(route_info) if isinstance(route_info, dict) else {},
        "chatAttachments": saved_atts,
        "remainingSteps": [],
        "stepOutputs": dict(getattr(read_res, "stepOutputs", None) or {}),
        "stepsExecuted": list(getattr(read_res, "stepsExecuted", None) or []),
        "ragSources": list(getattr(read_res, "ragSources", None) or []),
        "actions": list(getattr(read_res, "actions", None) or []),
        "v3Commands": list(getattr(read_res, "v3Commands", None) or []),
    }


def build_clarify_action(
    session_id: str,
    original_query: str,
    question: str,
    choices: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Tạo action `disambiguation_choices` tương thích Frontend cho lượt hỏi làm rõ."""
    return {
        "type": "disambiguation_choices",
        "data": {
            "sessionId": str(session_id or "").strip(),
            "stepId": "clarify",
            "entityType": "clarify_intent",
            "query": (original_query or "").strip(),
            "prompt": (question or "").strip() or DEFAULT_CLARIFY_QUESTION,
            "choices": list(choices or []),
        },
    }


def unpack_clarify_resume(
    paused_session: Dict[str, Any],
    chosen_item: Optional[Dict[str, Any]],
    fallback_message: str,
) -> Dict[str, Any]:
    """Giải nén phiên `clarify_intent` sau khi người dùng chọn chip hoặc trả lời tiếp."""
    sess = paused_session if isinstance(paused_session, dict) else {}
    item = chosen_item if isinstance(chosen_item, dict) else {}
    orig_q = str(sess.get("originalQuery") or "").strip()
    reply_hint = str(item.get("replyText") or item.get("label") or fallback_message or "").strip()
    resolved_msg = f"{orig_q} — Lựa chọn xác nhận: {reply_hint}" if orig_q and reply_hint else (reply_hint or orig_q)
    raw_slots = sess.get("missingSlots") if isinstance(sess.get("missingSlots"), list) else []
    raw_draft = sess.get("draftArgs") if isinstance(sess.get("draftArgs"), dict) else {}
    return {
        "sessionId": str(sess.get("sessionId") or "").strip(),
        "originalQuery": orig_q,
        "replyHint": reply_hint,
        "resolvedMessage": resolved_msg,
        "pendingTool": str(sess.get("pendingTool") or "").strip(),
        "missingSlots": [str(s).strip() for s in raw_slots if str(s).strip()],
        "draftArgs": dict(raw_draft),
        "currentScreen": str(sess.get("currentScreen") or "").strip(),
    }


def restore_clarify_resume_state(
    paused_session: Dict[str, Any],
    chosen_item: Optional[Dict[str, Any]],
    fallback_message: str,
    ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Khôi phục toàn bộ ngữ cảnh (`resolvedMessage`, `routeInfo`, `priorReadRes`, `chatAttachments`) khi resume clarify."""
    sess = paused_session if isinstance(paused_session, dict) else {}
    base = unpack_clarify_resume(sess, chosen_item, fallback_message)
    saved_atts = sess.get("chatAttachments")
    if isinstance(ctx, dict) and isinstance(saved_atts, list) and saved_atts and not ctx.get("_chatAttachments"):
        ctx["_chatAttachments"] = [dict(a) for a in saved_atts if isinstance(a, dict)]

    saved_route = sess.get("routeInfo")
    route_info = dict(saved_route) if isinstance(saved_route, dict) and saved_route else None

    step_outputs = sess.get("stepOutputs") if isinstance(sess.get("stepOutputs"), dict) else {}
    steps_exec = [
        {**dict(s), "fromPriorTurn": True} for s in (sess.get("stepsExecuted") or []) if isinstance(s, dict)
    ] if isinstance(sess.get("stepsExecuted"), list) else []
    rag_srcs = sess.get("ragSources") if isinstance(sess.get("ragSources"), list) else []
    actions = sess.get("actions") if isinstance(sess.get("actions"), list) else []
    v3_cmds = sess.get("v3Commands") if isinstance(sess.get("v3Commands"), list) else []

    prior_read_res = None
    if step_outputs or steps_exec or rag_srcs or actions or v3_cmds:
        try:
            from .plan_executor import ExecutionResult
        except ImportError:
            from src.quanta_v3.plan_executor import ExecutionResult
        prior_read_res = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=list(steps_exec),
            stepOutputs=dict(step_outputs),
            actions=list(actions),
            v3Commands=list(v3_cmds),
            ragSources=list(rag_srcs),
        )

    return {
        **base,
        "routeInfo": route_info,
        "priorReadRes": prior_read_res,
    }


def build_prior_obs_block(prior_read_res: Any, compact_fn: Callable[..., str]) -> str:
    """Định dạng phần `stepOutputs` đã đọc trước khi clarify để chèn vào system prompt Planner."""
    step_outputs = getattr(prior_read_res, "stepOutputs", None) if prior_read_res is not None else None
    if not isinstance(step_outputs, dict) or not step_outputs:
        return ""
    obs_txt = compact_fn(step_outputs, max_chars=2500)
    if not obs_txt or obs_txt == "{}":
        return ""
    return f"\n\nDỮ LIỆU ĐÃ ĐỌC Ở LƯỢT TRƯỚC (trước khi hỏi làm rõ; giữ nguyên biến đã đọc):\n{obs_txt}"


async def save_clarify_session_if_ready(
    plan_obj: Dict[str, Any],
    message: str,
    user_key: str,
    session_store: Any,
    *,
    pending_tool: str = "",
    missing_slots: Optional[List[str]] = None,
    draft_args: Optional[Dict[str, Any]] = None,
    current_screen: str = "",
    read_res: Any = None,
    route_info: Optional[Dict[str, Any]] = None,
    ctx: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[Dict[str, Any]]]:
    """Chuẩn hóa question + option chips và lưu phiên `clarify_intent` khi có từ 2 lựa chọn hợp lệ trở lên."""
    clarify_q = str(plan_obj.get("question") or "").strip() or DEFAULT_CLARIFY_QUESTION
    formatted_opts = normalize_clarify_options(plan_obj.get("options"))
    clarify_actions: List[Dict[str, Any]] = []
    if len(formatted_opts) >= 2 and session_store is not None:
        clarify_sid = uuid4().hex[:16]
        clarify_actions.append(build_clarify_action(clarify_sid, message, clarify_q, formatted_opts))
        session_payload = pack_clarify_session(
            clarify_sid,
            user_key,
            message,
            clarify_q,
            formatted_opts,
            pending_tool=pending_tool,
            missing_slots=missing_slots,
            draft_args=draft_args,
            current_screen=current_screen,
            read_res=read_res,
            route_info=route_info,
            ctx=ctx,
        )
        await asyncio.to_thread(session_store.save_session, session_payload)
    return clarify_q, clarify_actions


_TERMINAL_ERROR_EXACT = frozenset({
    "UNAUTHENTICATED",
    "QUOTA_EXHAUSTED",
    "HTTP_401",
    "HTTP_403",
    "POLICY_REFUSAL",
    "INTERNAL_METADATA_LEAK",
    "UNSUPPORTED_CAPABILITY",
    "UNSAFE_ACTION",
    "PRECONDITION_FAILED",
})
_TERMINAL_ERROR_PREFIXES = ("FORBIDDEN_", "MODULE_IN_MAINTENANCE")
_TERMINAL_ERROR_SUFFIXES = ("_PERMISSION_DENIED",)

_RECOVERABLE_ERROR_EXACT = frozenset({
    "VARIABLE_BINDING_ERROR",
    "ENTITY_NOT_FOUND",
    "QUESTION_COUNT_MISMATCH",
    "MISSING_REQUIRED_PARAM",
    "UI_ELEMENT_OFF_SCREEN",
    "TOOL_NOT_FOUND",
    "MISSING_GROUP_ID",
    "MISSING_TARGET_ID",
    "MISSING_QGROUP_TARGET",
    "QGROUP_TARGET_NOT_FOUND",
    "MISSING_BOOK_TARGET",
    "MISSING_ISSUE_DETAILS",
    "MISSING_POST_CONTENT",
    "MISSING_COMMENT_CONTENT",
    "USE_QGROUP_TOOL_FOR_QG",
    "USE_STUDY_GROUP_TOOL_FOR_SGRP",
})
_RECOVERABLE_ERROR_PREFIXES = ("HTTP_422", "MISSING_", "INVALID_")


def is_recoverable_error_code(err_code: Any) -> bool:
    """Phân biệt lỗi có thể tự sửa (Read/Pre-mutation) với lỗi đầu cuối (Auth/RBAC/Maintenance/Quota)."""
    code = str(err_code or "").strip().upper()
    if not code:
        return False
    if code in _TERMINAL_ERROR_EXACT or code.startswith(_TERMINAL_ERROR_PREFIXES) or code.endswith(_TERMINAL_ERROR_SUFFIXES):
        return False
    if code in _RECOVERABLE_ERROR_EXACT or code.startswith(_RECOVERABLE_ERROR_PREFIXES):
        return True
    return False


def should_retry_read_error(
    latest_exec_res: Any,
    read_error_retry: int,
    sim_plan_fn: Any,
    t_start: float,
    time_budget: float,
    turn_deadline: Optional[float],
) -> bool:
    """Kiểm tra điều kiện retry an toàn cho vòng đọc Phase 1 (tối đa 2 lần, chỉ retry failed/blocked_precondition)."""
    if getattr(latest_exec_res, "status", "") not in ("failed", "blocked_precondition"):
        return False
    if sim_plan_fn is not None or read_error_retry >= 2:
        return False
    if (time.perf_counter() - t_start) >= time_budget:
        return False
    if turn_deadline is not None and (turn_deadline - time.monotonic()) <= 2.5:
        return False
    return is_recoverable_error_code(getattr(latest_exec_res, "errorCode", ""))


def build_read_error_retry_content(
    cur_contents: List[Any],
    model_content: Any,
    batch_steps: Sequence[Dict[str, Any]],
    raw_fc_names: Sequence[str],
    latest_exec_res: Any,
    retry_num: int,
    compact_fn: Callable[..., str],
) -> List[Any]:
    """Đóng gói lỗi đọc có thể khắc phục thành `FunctionResponse` (bảo toàn `thought_signature`) để Planner tự sửa."""
    step_outputs = dict(getattr(latest_exec_res, "stepOutputs", None) or {})
    top_err = str(getattr(latest_exec_res, "errorCode", "") or "READ_FAILED").strip()
    top_hint = str(getattr(latest_exec_res, "errorMessage", "") or "").strip()

    if model_content is None:
        msg = (
            f"Lần đọc dữ liệu thất bại (mã lỗi: {top_err}; gợi ý: {top_hint or 'không có'}). "
            f"Hãy điều chỉnh tham số ngắn gọn hơn hoặc dùng `capabilities.discover` / `__planner_clarify__` (lần thử {retry_num}/2)."
        )
        return list(cur_contents) + [types.Content(role="user", parts=[types.Part(text=msg)])]

    resp_parts: List[types.Part] = []
    for st, rn in zip(batch_steps, raw_fc_names):
        st_id = str(st.get("id") or "")
        st_out = step_outputs.get(st_id)
        if isinstance(st_out, dict) and st_out.get("ok"):
            try:
                compact_dict = json.loads(compact_fn({st_id: st_out}, max_chars=1800)).get(st_id, {"ok": True})
            except Exception:
                compact_dict = {"ok": True}
            resp_parts.append(types.Part.from_function_response(name=rn, response={"result": compact_dict}))
        else:
            err_code = str((st_out or {}).get("error") if isinstance(st_out, dict) else "") or top_err
            hint = str((st_out or {}).get("hint") if isinstance(st_out, dict) else "") or top_hint
            err_payload = {
                "ok": False,
                "errorCode": err_code,
                "hint": hint,
                "note": (
                    f"Lượt đọc gặp lỗi có thể sửa ({err_code}). Hãy thử lại với từ khóa/tham số chính xác hơn, "
                    f"dùng `capabilities.discover`, hoặc hỏi làm rõ bằng `__planner_clarify__` (lần thử {retry_num}/2)."
                ),
            }
            resp_parts.append(types.Part.from_function_response(name=rn, response={"result": err_payload}))
    return list(cur_contents) + [model_content, types.Content(role="user", parts=resp_parts)]


def _has_succeeded_write_step(
    steps_executed: Sequence[Dict[str, Any]],
    raw_steps: Sequence[Dict[str, Any]],
    executed_plan: Sequence[Dict[str, Any]],
    bridge: Any,
    is_readonly_fn: Callable[..., bool],
) -> bool:
    """Trả về True nếu ĐÃ CÓ ít nhất 1 bước Write thành công (chống retry lặp mutation)."""
    args_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for st in list(executed_plan or []) + list(raw_steps or []):
        if isinstance(st, dict) and st.get("id") and st.get("tool"):
            args_by_key[(str(st["id"]).strip(), str(st["tool"]).strip())] = dict(st.get("args") or {})
    for s in steps_executed or []:
        if not isinstance(s, dict) or not s.get("ok"):
            continue
        tool_name = str(s.get("tool") or "").strip()
        if not tool_name:
            continue
        st_id = str(s.get("id") or "").strip()
        eff_args = s.get("args") if isinstance(s.get("args"), dict) else args_by_key.get((st_id, tool_name))
        if not is_readonly_fn(tool_name, eff_args, bridge):
            return True
    return False


async def resolve_control_mode_turn(
    mode: str,
    plan_obj: Any,
    read_res: Any,
    message: str,
    user_key: str,
    session_store: Any,
    route_info: Dict[str, Any],
    ctx: Dict[str, Any],
    prepare_clarify_fn: Callable[..., Any],
) -> Tuple[str, List[Dict[str, Any]], str, List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Chuẩn hóa câu trả lời và actions cho nhánh điều khiển `refuse` / `clarify` (kể cả sau recovery)."""
    trace = [{"name": s.get("tool"), "ok": s.get("ok"), "errorCode": s.get("error", "")} for s in read_res.stepsExecuted] if read_res else []
    rags = list(read_res.ragSources) if read_res else []
    if mode == "refuse":
        txt = str((plan_obj or {}).get("user_message") or "").strip() or "Dạ yêu cầu này hiện không thuộc phạm vi hỗ trợ an toàn của Quanta nên em xin phép từ chối ạ."
        return txt, [], "policy_refuse", trace, rags
    eff_plan = plan_obj or {}
    eff_read_res = read_res
    if not eff_plan.get("_groupClarifyCompleted"):
        comp = await complete_group_clarify_options(
            eff_plan, eff_read_res, ctx, pending_tool=str(eff_plan.get("pendingTool") or ""), message=message
        )
        eff_plan = comp["planObj"]
        eff_read_res = comp["readRes"]
        trace = [{"name": s.get("tool"), "ok": s.get("ok"), "errorCode": s.get("error", "")} for s in eff_read_res.stepsExecuted] if eff_read_res else trace
        rags = list(eff_read_res.ragSources) if eff_read_res else rags
    try:
        from .group_and_workflow_guard import is_repeated_clarify_turn
        from .turn_truth_guard import sanitize_call_clarify_question
    except ImportError:
        from src.quanta_v3.group_and_workflow_guard import is_repeated_clarify_turn
        from src.quanta_v3.turn_truth_guard import sanitize_call_clarify_question
    eff_q_raw = sanitize_call_clarify_question(str(eff_plan.get("question") or "").strip(), message)
    if eff_q_raw:
        eff_plan = {**eff_plan, "question": eff_q_raw}
    ctx_hist = (ctx or {}).get("_safeHistory") if isinstance(ctx, dict) else None
    if is_repeated_clarify_turn(eff_q_raw, ctx_hist):
        return (
            "Dạ em đã hỏi làm rõ ở lượt trước nhưng chưa xác định được đúng đối tượng hoặc phạm vi cụ thể. "
            "Thầy/Cô vui lòng nêu rõ tên đích đến duy nhất (hoặc ghi rõ 'tất cả các lớp/nhóm' nếu muốn gửi hàng loạt) để em thực hiện ngay ạ.",
            [],
            "clarify_limit_reached",
            trace,
            rags,
        )
    clarify_q, clarify_actions = await prepare_clarify_fn(eff_plan, message, user_key, session_store, read_res=eff_read_res, route_info=route_info, ctx=ctx)
    return clarify_q, clarify_actions, "clarify", trace, rags


def _build_pre_mutation_seed_res(exec_res: Any) -> Any:
    """Chỉ giữ lại output của các bước Read đã chạy thành công trước khi lỗi để phục vụ vòng recovery."""
    kept_exec = [dict(s) for s in (getattr(exec_res, "stepsExecuted", None) or []) if isinstance(s, dict) and s.get("ok")]
    kept_ids = {str(s.get("id") or "") for s in kept_exec}
    raw_outs = getattr(exec_res, "stepOutputs", None) or {}
    kept_outs = {k: v for k, v in raw_outs.items() if k in kept_ids or (isinstance(v, dict) and v.get("ok"))}
    if not kept_exec and not kept_outs:
        return None
    try:
        from .plan_executor import ExecutionResult
    except ImportError:
        from src.quanta_v3.plan_executor import ExecutionResult
    return ExecutionResult(
        ok=True,
        status="completed",
        stepsExecuted=kept_exec,
        stepOutputs=kept_outs,
        actions=list(getattr(exec_res, "actions", None) or []),
        v3Commands=list(getattr(exec_res, "v3Commands", None) or []),
        ragSources=list(getattr(exec_res, "ragSources", None) or []),
    )


async def execute_plan_with_bounded_recovery(
    *,
    executor: Any,
    raw_steps: List[Dict[str, Any]],
    snapshot: Dict[str, Any],
    ctx: Dict[str, Any],
    message: str,
    generator: Any,
    status_callback: Any,
    read_res: Any,
    planner_sys: str,
    planner_contents: List[Any],
    planner_tools: List[types.Tool],
    token_tally: Dict[str, int],
    executed_plan: List[Dict[str, Any]],
    bridge: Any,
    is_sim_llm: bool,
    turn_deadline: Optional[float],
) -> AsyncGenerator[Dict[str, Any], None]:
    """Thực thi plan kèm tối đa 1 vòng tự sửa lỗi tiền ghi (chỉ chạy khi chưa có bước Write nào thành công)."""
    try:
        from .input_and_entity_guard import guard_complaint_blocks_write_replay, guard_low_signal_or_unmatched_clarify_write, guard_reopen_intent_blocks_exam_generate
    except ImportError:
        from src.quanta_v3.input_and_entity_guard import guard_complaint_blocks_write_replay, guard_low_signal_or_unmatched_clarify_write, guard_reopen_intent_blocks_exam_generate  # type: ignore
    blocked_clarify = guard_low_signal_or_unmatched_clarify_write(raw_steps, message, ctx) or guard_reopen_intent_blocks_exam_generate(raw_steps, message) or guard_complaint_blocks_write_replay(raw_steps, message, snapshot, ctx)
    if blocked_clarify is not None:
        yield {"type": "_exec_recovery_done", "execRes": read_res, "mode": "clarify", "plan": blocked_clarify, "readRes": read_res}
        return

    exec_res = await executor.execute_plan(
        steps=raw_steps,
        snapshot=snapshot,
        context=ctx,
        user_message=message,
        generator=generator,
        status_callback=status_callback,
        initial_step_outputs=read_res.stepOutputs if read_res else None,
        initial_actions=read_res.actions if read_res else None,
        initial_commands=read_res.v3Commands if read_res else None,
        initial_executed=read_res.stepsExecuted if read_res else None,
        initial_rag_sources=read_res.ragSources if read_res else None,
        enforce_preconditions=True,
    )

    try:
        from .planner_prompt import _compact_read_observations
        from .planner_tool_calling import run_planner_phase1_loop
        from .react_readonly import is_readonly_step
    except ImportError:
        from src.quanta_v3.planner_prompt import _compact_read_observations
        from src.quanta_v3.planner_tool_calling import run_planner_phase1_loop
        from src.quanta_v3.react_readonly import is_readonly_step

    can_recover = (
        not is_sim_llm
        and not exec_res.ok
        and exec_res.status in ("failed", "blocked_precondition")
        and is_recoverable_error_code(exec_res.errorCode)
        and (turn_deadline is None or (turn_deadline - time.monotonic()) > 4.0)
        and not _has_succeeded_write_step(exec_res.stepsExecuted, raw_steps, executed_plan, bridge, is_readonly_step)
    )
    if not can_recover:
        yield {"type": "_exec_recovery_done", "execRes": exec_res}
        return

    failed_steps = [s for s in (exec_res.stepsExecuted or []) if isinstance(s, dict) and not s.get("ok")]
    obs_txt = _compact_read_observations(dict(exec_res.stepOutputs or {}), max_chars=1800)
    err_ctx = json.dumps(
        {
            "errorCode": exec_res.errorCode,
            "errorMessage": exec_res.errorMessage,
            "failedSteps": failed_steps,
            "stepOutputsSummary": json.loads(obs_txt) if obs_txt.startswith("{") else {},
        },
        ensure_ascii=False,
    )
    recovery_contents = list(planner_contents) + [
        types.Content(
            role="user",
            parts=[
                types.Part(
                    text=(
                        f"KẾ HOẠCH TRƯỚC THẤT BẠI TRƯỚC KHI GHI DỮ LIỆU:\n{err_ctx}\n"
                        "Hãy tự sửa tham số/biến `$step.field`, tìm kiếm lại đối tượng hoặc dùng `__planner_clarify__` "
                        "(không lặp lại bước sai cũ)."
                    )
                )
            ],
        )
    ]

    seed_res = _build_pre_mutation_seed_res(exec_res)
    rec_mode, rec_plan, rec_read_res = "", None, seed_res
    try:
        async for ev in run_planner_phase1_loop(
            generator=generator,
            planner_sys=planner_sys,
            base_contents=recovery_contents,
            planner_tools=planner_tools,
            executor=executor,
            snapshot=snapshot,
            ctx=ctx,
            message=message,
            token_tally=token_tally,
            sim_plan_fn=None,
            executed_plan=executed_plan,
            status_callback=status_callback,
            bridge=bridge,
            turn_deadline=turn_deadline,
            initial_read_res=seed_res,
            thinking_budget=256,
            thinking_level="low",
        ):
            if ev.get("type") == "ping":
                yield ev
            elif ev.get("type") == "_phase1_done":
                rec_mode = str(ev.get("mode") or "")
                rec_plan = ev.get("plan")
                if ev.get("readRes") is not None:
                    rec_read_res = ev["readRes"]
    except RuntimeError as exc:
        if "StopIteration" in str(exc):
            yield {"type": "_exec_recovery_done", "execRes": exec_res}
            return
        raise
    except StopIteration:
        yield {"type": "_exec_recovery_done", "execRes": exec_res}
        return

    rec_read_ok = rec_read_res is None or (rec_read_res.ok and rec_read_res.status == "completed")
    if rec_mode in ("clarify", "refuse", "react_readonly") and rec_read_ok:
        yield {"type": "_exec_recovery_done", "execRes": None, "mode": rec_mode, "plan": rec_plan, "readRes": rec_read_res}
        return

    if rec_mode == "plan" and isinstance(rec_plan, dict) and isinstance(rec_plan.get("steps"), list) and rec_plan["steps"]:
        new_steps = [s for s in rec_plan["steps"] if isinstance(s, dict)]
        executed_plan.extend(new_steps)
        retry_res = await executor.execute_plan(
            steps=new_steps,
            snapshot=snapshot,
            context=ctx,
            user_message=message,
            generator=generator,
            status_callback=status_callback,
            initial_step_outputs=rec_read_res.stepOutputs if rec_read_res else None,
            initial_actions=rec_read_res.actions if rec_read_res else None,
            initial_commands=rec_read_res.v3Commands if rec_read_res else None,
            initial_executed=rec_read_res.stepsExecuted if rec_read_res else None,
            initial_rag_sources=rec_read_res.ragSources if rec_read_res else None,
            enforce_preconditions=True,
        )
        yield {"type": "_exec_recovery_done", "execRes": retry_res}
        return

    yield {"type": "_exec_recovery_done", "execRes": exec_res}


def make_step_trace_entry(step_id: str, tool_name: str, resolved_args: Dict[str, Any], out: Dict[str, Any]) -> Dict[str, Any]:
    """Tạo bản ghi `stepsExecuted` có `argsSig` nhất quán với `react_readonly.py`."""
    try:
        args_sig = json.dumps(resolved_args or {}, sort_keys=True, ensure_ascii=False)[:120]
    except Exception:
        args_sig = str(resolved_args or {})[:120]
    return {
        "id": step_id,
        "tool": tool_name,
        "ok": bool(out.get("ok")),
        "error": str(out.get("error") or ""),
        "argsSig": args_sig,
    }


def format_turn_tool_trace(steps_executed: Any) -> List[Dict[str, Any]]:
    """Chỉ xuất các tool thực sự chạy ở lượt hiện tại (bỏ qua bước `fromPriorTurn` trước clarify) kèm `argsSig`."""
    trace: List[Dict[str, Any]] = []
    for s in (steps_executed or []):
        if not isinstance(s, dict) or s.get("fromPriorTurn"):
            continue
        item: Dict[str, Any] = {"name": s.get("tool"), "ok": s.get("ok"), "errorCode": s.get("error", "")}
        if s.get("argsSig"):
            item["argsSig"] = str(s["argsSig"])[:120]
        trace.append(item)
    return trace


def seed_seen_calls_from_prior(initial_read_res: Any) -> set:
    """Nạp sẵn `(tool, argsSig)` từ các bước đọc trước khi `clarify_resume` để tránh gọi lặp tool."""
    seeded = set()
    for s in (getattr(initial_read_res, "stepsExecuted", None) or []):
        if isinstance(s, dict) and s.get("tool") and s.get("argsSig"):
            seeded.add((str(s["tool"]), str(s["argsSig"])[:120]))
    return seeded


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
        from .turn_truth_guard import sanitize_call_clarify_question
        from .group_and_workflow_guard import is_broadcast_all_groups_intent, is_clarify_question_compatible_with_groups
    except ImportError:
        from src.quanta_v3.turn_truth_guard import sanitize_call_clarify_question
        from src.quanta_v3.group_and_workflow_guard import is_broadcast_all_groups_intent, is_clarify_question_compatible_with_groups

    if q_txt:
        q_txt = sanitize_call_clarify_question(q_txt, message)
        base_plan["question"] = q_txt

    # B1: User nói rõ "tất cả các nhóm / mọi nhóm" -> không cưỡng bức hỏi chọn 1 nhóm
    if is_broadcast_all_groups_intent(message):
        base_plan["_groupClarifyCompleted"] = True
        return {"planObj": base_plan, "readRes": read_res, "candidates": [], "singleCandidate": None, "broadcastIntent": True}

    # B2: Nếu LLM đang hỏi về sách/giáo trình/đề thi mà KHÔNG hỏi nhóm -> tuyệt đối không đè nút chọn nhóm
    eff_slots = base_plan.get("missingSlots") if isinstance(base_plan.get("missingSlots"), list) else None
    if not is_clarify_question_compatible_with_groups(q_txt, pending_tool=eff_pending, missing_slots=eff_slots):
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
            base_plan["question"] = sanitize_call_clarify_question(
                "Dạ hệ thống tìm thấy nhiều nhóm và lớp học tập. Thầy/Cô muốn chọn mục nào bên dưới ạ?",
                message,
            )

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
    try:
        from .group_and_workflow_guard import is_broadcast_all_groups_intent
    except ImportError:
        from src.quanta_v3.group_and_workflow_guard import is_broadcast_all_groups_intent
    if is_broadcast_all_groups_intent(user_message):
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


def normalize_planner_fn_name(raw_name: Any) -> str:
    """Chuẩn hóa tên hàm Phase 1 (bóc dấu `:` thừa ở đuôi và tiền tố namespace nếu có)."""
    raw = str(raw_name or "").strip().rstrip(":").strip()
    return raw.split(":")[-1].strip() if ":" in raw else raw


_PLANNER_CTRL_MAP = {
    "__planner_refuse__": ("refuse", lambda a: {"mode": "refuse", "reason": str(a.get("reason") or "POLICY_REFUSAL"), "user_message": str(a.get("user_message") or "").strip()}),
    "__planner_clarify__": ("clarify", lambda a: {"mode": "clarify", "question": str(a.get("question") or "").strip(), "options": a.get("options") if isinstance(a.get("options"), list) else []}),
    "__planner_react_readonly__": ("react_readonly", lambda _a: {"mode": "react_readonly"}),
}


def partition_planner_fn_calls(
    fn_calls: Sequence[Any],
    *,
    control_names: Sequence[str],
    is_readonly_fn: Callable[[str, Dict[str, Any]], bool],
    normalize_tool_fn: Callable[[str], str],
    seen_calls: Any,
    prefix: str,
    read_round: int,
) -> Dict[str, Any]:
    """Phân tách control tools và domain/OpenAPI tools, ưu tiên đọc dữ liệu trước clarify."""
    ctrl_set = set(control_names)
    refuse_fc = None
    other_ctrl_fc = None
    batch_steps: List[Dict[str, Any]] = []
    raw_fc_names: List[str] = []
    deferred_ctrl_raw_names: List[str] = []

    for idx, fc in enumerate(fn_calls):
        orig_raw = str(getattr(fc, "name", "") or "").strip()
        norm_name = normalize_planner_fn_name(orig_raw)
        if not norm_name:
            continue
        if norm_name == "__planner_refuse__" and refuse_fc is None:
            refuse_fc = (norm_name, orig_raw, fc)
            deferred_ctrl_raw_names.append(orig_raw)
            continue
        if norm_name in ("__planner_clarify__", "__planner_react_readonly__") and other_ctrl_fc is None:
            other_ctrl_fc = (norm_name, orig_raw, fc)
            deferred_ctrl_raw_names.append(orig_raw)
            continue
        if norm_name in ctrl_set or norm_name.startswith("__planner_"):
            deferred_ctrl_raw_names.append(orig_raw)
            continue
        norm_tool = normalize_tool_fn(norm_name)
        fc_args = dict(getattr(fc, "args", None) or {})
        step_id = f"{prefix}s{idx + 1}" if read_round > 0 else f"s{idx + 1}"
        batch_steps.append({"id": step_id, "tool": norm_tool, "args": fc_args})
        raw_fc_names.append(orig_raw)

    if refuse_fc is not None:
        c_name, _, c_fc = refuse_fc
        c_mode, build_plan = _PLANNER_CTRL_MAP[c_name]
        return {"control": (c_mode, build_plan(dict(getattr(c_fc, "args", None) or {}))), "batch_steps": [], "raw_fc_names": [], "deferred_ctrl_raw_names": []}

    def _sig(st: Dict[str, Any]) -> Tuple[str, str]:
        try:
            return (st["tool"], json.dumps(st["args"], sort_keys=True, ensure_ascii=False)[:120])
        except Exception:
            return (st["tool"], str(st["args"])[:120])

    all_readonly = bool(batch_steps) and all(is_readonly_fn(st["tool"], st["args"]) for st in batch_steps)
    has_unseen_readonly = all_readonly and any(_sig(st) not in seen_calls for st in batch_steps)
    if other_ctrl_fc is not None and not has_unseen_readonly:
        c_name, _, c_fc = other_ctrl_fc
        c_mode, build_plan = _PLANNER_CTRL_MAP[c_name]
        return {"control": (c_mode, build_plan(dict(getattr(c_fc, "args", None) or {}))), "batch_steps": [], "raw_fc_names": [], "deferred_ctrl_raw_names": []}

    return {
        "control": None,
        "batch_steps": batch_steps,
        "raw_fc_names": raw_fc_names,
        "deferred_ctrl_raw_names": deferred_ctrl_raw_names if other_ctrl_fc is not None else [],
    }


def _canonical_call_sig(tool_name: str, args: Dict[str, Any]) -> Tuple[str, str]:
    """Chữ ký chuẩn hóa `(tool_name, normalized_args)` để chặn gọi lặp read-only giữa các vòng."""
    clean_args = {str(k): v for k, v in (args or {}).items() if v is not None and v != ""}
    try:
        arg_str = json.dumps(clean_args, sort_keys=True, ensure_ascii=False)[:400]
    except Exception:
        arg_str = str(clean_args)[:400]
    return (str(tool_name or "").strip(), arg_str)


def split_duplicate_read_calls(
    batch_steps: Sequence[Dict[str, Any]],
    raw_fc_names: Sequence[str],
    seen_calls: set[Tuple[str, str]],
) -> Tuple[List[Dict[str, Any]], List[str], List[Dict[str, Any]], List[str]]:
    """Tách các lệnh đọc mới (`fresh`) và lệnh đọc trùng (`dup`) để không đánh DB lặp lại."""
    fresh_steps: List[Dict[str, Any]] = []
    fresh_raws: List[str] = []
    dup_steps: List[Dict[str, Any]] = []
    dup_raws: List[str] = []
    local_seen: set[Tuple[str, str]] = set()
    for st, rn in zip(batch_steps, raw_fc_names):
        sig = _canonical_call_sig(str(st.get("tool") or ""), st.get("args") or {})
        if sig in seen_calls or sig in local_seen:
            dup_steps.append(st)
            dup_raws.append(rn)
        else:
            local_seen.add(sig)
            fresh_steps.append(st)
            fresh_raws.append(rn)
    return fresh_steps, fresh_raws, dup_steps, dup_raws


def cap_phase1_tool_response(
    tool_name: str,
    step_out: Any,
    max_chars: int = 6000,
) -> Dict[str, Any]:
    """Áp đặt trần kích thước cứng cho từng `function_response` nạp vào Phase 1 (chặn phình 71K token)."""
    if not isinstance(step_out, dict):
        return {"ok": False}
    eff_max = max(400, min(int(max_chars or 6000), 6000))
    t_name = str(tool_name or "").strip()

    if t_name == "exam.list" and isinstance(step_out.get("items"), list):
        compact_items: List[Dict[str, Any]] = []
        for it in step_out["items"][:25]:
            if not isinstance(it, dict):
                continue
            qs_val = it.get("questions") if isinstance(it.get("questions"), list) else None
            q_cnt = it.get("questionCount") if it.get("questionCount") is not None else (len(qs_val) if qs_val is not None else None)
            row: Dict[str, Any] = {
                k: it.get(k)
                for k in ("id", "title", "subject", "questionCount", "createdAt", "status")
                if it.get(k) is not None and it.get(k) != ""
            }
            if q_cnt is not None and "questionCount" not in row:
                row["questionCount"] = q_cnt
            compact_items.append(row)
        trimmed: Dict[str, Any] = {
            "ok": bool(step_out.get("ok")),
            "items": compact_items,
            "count": int(step_out.get("count") if step_out.get("count") is not None else len(compact_items)),
        }
        if step_out.get("error"):
            trimmed["error"] = step_out["error"]
        if step_out.get("hint"):
            trimmed["hint"] = str(step_out["hint"])[:300]
        raw_j = json.dumps(trimmed, ensure_ascii=False)
        if len(raw_j) <= eff_max:
            return trimmed
        trimmed["items"] = compact_items[:8]
        trimmed["_truncated"] = True
        return trimmed

    if step_out.get("error") == "DUPLICATE_READ_CALL_SKIPPED":
        return {
            "ok": True,
            "skipped": True,
            "code": "DUPLICATE_READ_CALL_SKIPPED",
            "note": "DUPLICATE_READ_CALL_SKIPPED: Dữ liệu đã có ở vòng trước; hãy chuyển sang hành động ghi/lưu đề hoặc hỏi rõ người dùng.",
        }

    try:
        full_j = json.dumps(step_out, ensure_ascii=False, default=str)
        if len(full_j) <= eff_max:
            return step_out
    except Exception:
        pass

    base_out: Dict[str, Any] = {"ok": bool(step_out.get("ok")), "_truncated": True}
    for k in ("id", "url", "error", "count", "hint"):
        if step_out.get(k) is not None and step_out.get(k) != "":
            val = step_out[k]
            base_out[k] = str(val)[:500] if isinstance(val, str) else val
    if isinstance(step_out.get("items"), list):
        budget_items = max(1, min(len(step_out["items"]), 10))
        shrunk: List[Any] = []
        for it in step_out["items"][:budget_items]:
            if isinstance(it, dict):
                s_it = {
                    ik: (str(iv)[:220] if isinstance(iv, str) else iv)
                    for ik, iv in it.items()
                    if ik != "questions" and ik != "chunks"
                }
                if isinstance(it.get("questions"), list):
                    s_it["questionCount"] = len(it["questions"])
                shrunk.append(s_it)
            else:
                shrunk.append(str(it)[:200])
        base_out["items"] = shrunk
    if len(json.dumps(base_out, ensure_ascii=False, default=str)) > eff_max:
        base_out["items"] = (base_out.get("items") or [])[:3]
    return base_out


def build_read_round_response_parts(
    fn_calls: Sequence[Any],
    batch_steps: Sequence[Dict[str, Any]],
    raw_fc_names: Sequence[str],
    accum_outputs: Dict[str, Any],
    compact_fn: Callable[..., str],
    normalize_tool_fn: Callable[[str], str],
    max_chars_per_response: int = 6000,
) -> List[types.Part]:
    """Sinh danh sách `FunctionResponse` đúng thứ tự 1-1 theo `fn_calls` (bảo toàn trần kích thước & chặn gọi lặp)."""
    eff_cap = max(400, min(int(max_chars_per_response or 6000), 6000))
    exec_iter = iter(zip(batch_steps, raw_fc_names))
    next_exec = next(exec_iter, None)
    resp_parts: List[types.Part] = []
    for fc in fn_calls:
        orig_raw = str(getattr(fc, "name", "") or "").strip()
        norm_name = normalize_planner_fn_name(orig_raw)
        if next_exec is not None and orig_raw == next_exec[1] and normalize_tool_fn(norm_name) == next_exec[0]["tool"]:
            st, rn = next_exec
            step_out = accum_outputs.get(st["id"]) or {}
            if isinstance(step_out, dict) and step_out.get("error") == "DUPLICATE_READ_CALL_SKIPPED":
                compact_dict = cap_phase1_tool_response(st["tool"], step_out, max_chars=eff_cap)
            else:
                try:
                    pre_capped = cap_phase1_tool_response(st["tool"], step_out, max_chars=eff_cap)
                    compact_str = compact_fn({st["id"]: pre_capped}, max_chars=min(eff_cap, 2400))
                    compact_dict = json.loads(compact_str).get(st["id"], {"ok": bool(step_out.get("ok"))})
                    if len(json.dumps(compact_dict, ensure_ascii=False, default=str)) > eff_cap:
                        compact_dict = cap_phase1_tool_response(st["tool"], compact_dict, max_chars=eff_cap)
                except Exception:
                    compact_dict = {"ok": bool(isinstance(step_out, dict) and step_out.get("ok"))}
            resp_parts.append(types.Part.from_function_response(name=rn, response={"result": compact_dict}))
            next_exec = next(exec_iter, None)
        elif orig_raw:
            resp_parts.append(
                types.Part.from_function_response(
                    name=orig_raw,
                    response={
                        "result": {
                            "deferred": True,
                            "note": (
                                "Hệ thống đã thực thi các công cụ đọc dữ liệu trước. "
                                "Hãy xem kết quả vừa trả về để thực thi trực tiếp nếu đã khớp duy nhất 1 đối tượng, "
                                "hoặc gọi `__planner_clarify__` kèm danh sách lựa chọn từ dữ liệu thật nếu vẫn còn >= 2 ứng viên."
                            ),
                        }
                    },
                )
            )
    return resp_parts


async def maybe_discover_and_replan_from_readonly(
    ctrl_mode: str,
    plan_obj: Any,
    read_res: Any,
    ctx: Dict[str, Any],
    message: str,
    *,
    route_info: Dict[str, Any],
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
    discover_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
) -> Tuple[str, Any, Any]:
    """
    D2: Khi Phase 1 rơi về `react_readonly` dù router chỉ cấp miền hẹp (vd màn `review` thiếu `studyGroup.manage`),
    thử tìm thêm V3 write/action tools qua `discover_missing_v3_tools` (tôn trọng RBAC) rồi replan 1 vòng.
    """
    if ctrl_mode != "react_readonly":
        return ctrl_mode, plan_obj, read_res
    if (route_info or {}).get("route_mode") == "fallback_all":
        return ctrl_mode, plan_obj, read_res
    if is_sim_llm and discover_fn is None:
        return ctrl_mode, plan_obj, read_res
    if turn_deadline is not None and (turn_deadline - time.monotonic()) <= 5.0 and discover_fn is None:
        return ctrl_mode, plan_obj, read_res

    try:
        from .capability_discovery import _append_decls_to_planner_tools, discover_missing_v3_tools
        from .tools_catalog import V3_TOOLS
    except ImportError:
        from src.quanta_v3.capability_discovery import _append_decls_to_planner_tools, discover_missing_v3_tools
        from src.quanta_v3.tools_catalog import V3_TOOLS

    existing_names: set = set()
    for tool_obj in (planner_tools or []):
        for fd in (getattr(tool_obj, "function_declarations", None) or []):
            fn = str(getattr(fd, "name", "") or "").strip()
            if fn:
                existing_names.add(fn)

    pw = ((snapshot or {}).get("workingMemory") or {}).get("pendingWorkflow") if isinstance(snapshot, dict) else None
    q_extra = ""
    if isinstance(pw, dict) and pw.get("goal"):
        q_extra = f" {pw.get('goal')} {pw.get('targetGroupName') or ''}"
    eff_query = f"{message or ''}{q_extra}".strip()
    user_role = str((snapshot or {}).get("role") or (ctx or {}).get("userRole") or "lecturer").strip().lower()

    eff_discover = discover_fn or discover_missing_v3_tools
    found = eff_discover(eff_query, existing_tool_names=existing_names, user_role=user_role, limit=5) or []
    write_hits = [it for it in found if isinstance(it, dict) and not it.get("readOnly") and str(it.get("name") or "") in V3_TOOLS and float(it.get("score") or 0.0) >= 1.0]
    if not write_hits:
        return ctrl_mode, plan_obj, read_res

    new_decls = [
        types.FunctionDeclaration(
            name=it["name"],
            description=V3_TOOLS[it["name"]]["description"],
            parameters=V3_TOOLS[it["name"]]["schema"],
        )
        for it in write_hits[:3]
    ]
    expanded_tools = list(planner_tools or [])
    added_names = _append_decls_to_planner_tools(expanded_tools, new_decls)
    if not added_names:
        return ctrl_mode, plan_obj, read_res
    if discover_fn is not None and is_sim_llm:
        return "discovered", {"discoveredTools": added_names, "mode": "react_readonly"}, read_res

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
                        f"Hệ thống vừa mở rộng thêm công cụ phù hợp ngoài miền ban đầu: {', '.join(added_names)}. "
                        "Hãy dùng công cụ mới nếu đúng yêu cầu thực thi của Thầy/Cô (không rơi về luồng chỉ đọc)."
                    )
                )
            ],
        )
    ]
    rec_mode, rec_plan, rec_read = "", None, read_res
    async for ev in run_planner_phase1_loop(
        generator=generator, planner_sys=planner_sys, base_contents=follow_contents, planner_tools=expanded_tools,
        executor=executor, snapshot=snapshot, ctx=ctx, message=message, token_tally=token_tally,
        sim_plan_fn=None, executed_plan=executed_plan, status_callback=status_callback, bridge=bridge,
        turn_deadline=turn_deadline, initial_read_res=read_res, thinking_budget=256, thinking_level="low",
    ):
        if ev.get("type") == "_phase1_done":
            rec_mode = str(ev.get("mode") or "")
            rec_plan = ev.get("plan")
            if ev.get("readRes") is not None:
                rec_read = ev["readRes"]
    if rec_mode in ("plan", "clarify") and isinstance(rec_plan, dict):
        return rec_mode, rec_plan, rec_read
    return ctrl_mode, plan_obj, read_res
