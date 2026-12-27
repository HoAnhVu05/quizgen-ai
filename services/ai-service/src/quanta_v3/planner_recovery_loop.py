# -*- coding: utf-8 -*-
"""Error recovery classification, control-mode resolution, and bounded loop."""
from __future__ import annotations
import asyncio, json, time
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Sequence, Tuple
from uuid import uuid4
from google.genai import types
from .planner_recovery_clarify import (
    DEFAULT_CLARIFY_QUESTION, build_clarify_action, make_step_trace_entry,
    normalize_clarify_options, save_clarify_session_if_ready,
)
from .planner_recovery_groups import complete_group_clarify_options, maybe_resolve_group_clarify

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
    except ImportError:
        from src.quanta_v3.group_and_workflow_guard import is_repeated_clarify_turn
    eff_q_raw = str(eff_plan.get("question") or "").strip()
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
        from .input_and_entity_guard import guard_low_signal_or_unmatched_clarify_write
    except ImportError:
        from src.quanta_v3.input_and_entity_guard import guard_low_signal_or_unmatched_clarify_write  # type: ignore
    blocked_clarify = guard_low_signal_or_unmatched_clarify_write(raw_steps, message, ctx)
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
