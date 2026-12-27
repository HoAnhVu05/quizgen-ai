# -*- coding: utf-8 -*-
"""
Quanta v3.2 — Thin Project Brain Orchestrator (`orchestrator.py`):
- Cung cấp `run_quanta_v3_stream(...)` và `run_quanta_v3(...)` tương thích hoàn toàn
  hợp đồng SSE / return dict của `copilot_agent.py` (`status`, `ping`, `chunk`, `done`).
- Điều phối 3 luồng: Casual Fast-Path, Read-Only ReAct (`react_readonly`), và
  3-Phase Structured Plan (`planner_prompt` -> `PlanExecutor` + `read_then_plan` -> `phase3_narrator`).
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any, AsyncGenerator, Dict, List, Optional

from google.genai import types

try:
    from .planner_tool_calling import build_planner_genai_tools, run_planner_phase1_loop
except ImportError:
    from src.quanta_v3.planner_tool_calling import build_planner_genai_tools, run_planner_phase1_loop

try:
    from ..copilot_router import DOMAINS, classify_execution_mode, route_intent
    from ..vn_lunar_calendar import format_vietnam_time_context
except (ImportError, ValueError):
    try:
        from src.copilot_router import DOMAINS, classify_execution_mode, route_intent
        from src.vn_lunar_calendar import format_vietnam_time_context
    except ImportError:
        from copilot_router import DOMAINS, classify_execution_mode, route_intent
        from vn_lunar_calendar import format_vietnam_time_context

try:
    from .error_catalog import format_orchestrator_exception_reply
    from .episodic_memory import format_episodic_prompt_block, retrieve_episodic_examples
    from .llm_runtime import _extract_suggestions, _extract_text, _generate_step_with_fallback, _sanitize_agent_history
    from .llm_sim import simulate_casual_response, simulate_phase3_reply, simulate_planner_response, simulate_react_readonly_step
    from .openapi_bridge import get_openapi_bridge
    from .phase3_narrator import (
        _build_confirmation_reply, _build_disambiguation_reply, _build_fallback_execution_summary,
        _build_fast_phase3_reply, _can_use_fast_phase3_template, _compact_step_item,
        _finalize_reply, _render_phase3_reply, _sanitize_user_facing_error,
    )
    from .plan_executor import ExecutionResult, PlanExecutor, get_flow_session_store, match_disambiguation_reply
    from .planner_prompt import (
        _build_closed_world_ui_facts, _build_planner_prompt, _build_planner_prompt_with_count,
        _compact_read_observations, _format_openapi_params, _format_tool_params,
        _is_restricted_ui_scope, _parse_json_object, _prepare_clarify_turn, _prune_empty_snap_values,
    )
    from .planner_recovery import build_prior_obs_block, execute_plan_with_bounded_recovery, format_turn_tool_trace, maybe_discover_and_replan_from_readonly, maybe_resolve_group_clarify, resolve_control_mode_turn, restore_clarify_resume_state
    from .working_memory import get_user_working_memory, record_turn_working_memory
    from .turn_truth_guard import build_casual_system_prompt; from .group_and_workflow_guard import should_prevent_casual_downgrade
    from .react_readonly import MAX_REACT_STEPS, _call_llm_streamed, _is_sim_llm_ctx, _run_read_then_plan_rounds, _run_readonly_react_path
    from .shared_runtime_store import get_model_timeouts
    from .state_snapshot import build_unified_state_snapshot
    from .tools_catalog import V3_TOOLS, execute_v3_tool, get_v3_tool_declarations
except ImportError:
    from src.quanta_v3.error_catalog import format_orchestrator_exception_reply
    from src.quanta_v3.episodic_memory import format_episodic_prompt_block, retrieve_episodic_examples
    from src.quanta_v3.llm_runtime import _extract_suggestions, _extract_text, _generate_step_with_fallback, _sanitize_agent_history
    from src.quanta_v3.llm_sim import simulate_casual_response, simulate_phase3_reply, simulate_planner_response, simulate_react_readonly_step
    from src.quanta_v3.openapi_bridge import get_openapi_bridge
    from src.quanta_v3.phase3_narrator import (
        _build_confirmation_reply, _build_disambiguation_reply, _build_fallback_execution_summary,
        _build_fast_phase3_reply, _can_use_fast_phase3_template, _compact_step_item,
        _finalize_reply, _render_phase3_reply, _sanitize_user_facing_error,
    )
    from src.quanta_v3.plan_executor import ExecutionResult, PlanExecutor, get_flow_session_store, match_disambiguation_reply
    from src.quanta_v3.planner_prompt import (
        _build_closed_world_ui_facts, _build_planner_prompt, _build_planner_prompt_with_count,
        _compact_read_observations, _format_openapi_params, _format_tool_params,
        _is_restricted_ui_scope, _parse_json_object, _prepare_clarify_turn, _prune_empty_snap_values,
    )
    from src.quanta_v3.planner_recovery import build_prior_obs_block, execute_plan_with_bounded_recovery, format_turn_tool_trace, maybe_discover_and_replan_from_readonly, maybe_resolve_group_clarify, resolve_control_mode_turn, restore_clarify_resume_state
    from src.quanta_v3.working_memory import get_user_working_memory, record_turn_working_memory
    from src.quanta_v3.turn_truth_guard import build_casual_system_prompt; from src.quanta_v3.group_and_workflow_guard import should_prevent_casual_downgrade
    from src.quanta_v3.react_readonly import MAX_REACT_STEPS, _call_llm_streamed, _is_sim_llm_ctx, _run_read_then_plan_rounds, _run_readonly_react_path
    from src.quanta_v3.shared_runtime_store import get_model_timeouts
    from src.quanta_v3.state_snapshot import build_unified_state_snapshot
    from src.quanta_v3.tools_catalog import V3_TOOLS, execute_v3_tool, get_v3_tool_declarations

_QUANTA_RUNTIME_VERSION = "3.2.0"


def _build_done_event(
    reply_out: str, actions: List[Dict[str, Any]], suggestions: List[str], rag_sources: List[Dict[str, Any]],
    route_info: Dict[str, Any], tool_count: int, v3_path: str, t_start: float,
    tool_trace_events: List[Dict[str, Any]], tool_errors: List[str], verifier_flags: List[str],
    leaked_tokens: List[str], v3_commands: List[Dict[str, Any]], token_tally: Dict[str, int],
    generator: Any, message: str, is_quota_429: bool = False, executed_plan: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    p_tok, c_tok = int(token_tally.get("prompt") or 0), int(token_tally.get("completion") or 0)
    if p_tok + c_tok == 0:
        p_tok, c_tok = max(60, len(message or "") // 4), max(20, len(reply_out or "") // 4)
    is_fb = bool(token_tally.get("fallbackModel"))
    eff_flags = list(verifier_flags) + (["fallback_model"] if is_fb and "fallback_model" not in verifier_flags else [])
    eff_model = str(token_tally.get("actualModel") or getattr(generator, "model_name", None) or os.getenv("AI_MODEL", "gemini-3-flash-preview").strip() or "gemini-3-flash-preview")
    return {
        "type": "done", "reply": reply_out, "actions": actions, "suggestedActions": suggestions, "ragSources": rag_sources[:8],
        "routing": {"domains": route_info.get("domains") or [], "routeMode": route_info.get("route_mode") or "fallback_all", "modeSource": route_info.get("modeSource") or "", "executionMode": route_info.get("executionMode") or "", "escalationTier": route_info.get("escalationTier") or "", "selectedToolCount": route_info.get("selectedToolCount") if route_info.get("selectedToolCount") is not None else tool_count, "toolCount": tool_count, "v3Path": v3_path, "quantaVersion": _QUANTA_RUNTIME_VERSION},
        "telemetry": {
            "latencyMs": int(round((time.perf_counter() - t_start) * 1000)), "calledTools": tool_trace_events, "toolErrors": tool_errors,
            "actionTypes": [str((a.get("data") or {}).get("actionType") or a.get("type") or "") for a in actions if isinstance(a, dict)],
            "verifierFlags": eff_flags, "leakedUiTokensSanitized": leaked_tokens, "v3Commands": v3_commands,
            "executedPlan": list(executed_plan or [])[:12], "incidentTriggered": "[QUANTA_INCIDENT_RECOVERY]" in (message or ""), "isQuota429": is_quota_429,
            "fallbackModel": is_fb, "primaryModel": str(token_tally.get("primaryModel") or ""), "modelsUsed": list(token_tally.get("modelsUsed") or []), "prevEval": token_tally.get("prevEval"),
        },
        "usage": {"promptTokens": p_tok, "completionTokens": c_tok, "totalTokens": p_tok + c_tok, "model": eff_model},
    }


def _dedupe_rag_sources(sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out, seen = [], set()
    for s in sources:
        if isinstance(s, dict):
            k = (s.get("documentName"), s.get("pageNumber"), s.get("chunkId"))
            if k not in seen:
                seen.add(k)
                out.append(s)
    return out


async def _emit_finalized_turn(
    raw_reply: str, actions: List[Dict[str, Any]], suggestions: List[str], rag_sources: List[Dict[str, Any]],
    route_info: Dict[str, Any], tool_count: int, v3_path: str, t_start: float,
    tool_trace_events: List[Dict[str, Any]], tool_errors: List[str], v3_commands: List[Dict[str, Any]],
    token_tally: Dict[str, int], generator: Any, message: str, executed_plan: Optional[List[Dict[str, Any]]] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    reply_out, out_sugg, v_flags, leaked = _finalize_reply(raw_reply, actions, message, suggestions, executed_tools_ok=sum(1 for e in tool_trace_events if isinstance(e, dict) and e.get("ok")), token_tally=token_tally)
    for i in range(0, len(reply_out), 120):
        yield {"type": "chunk", "text": reply_out[i : i + 120]}
    yield _build_done_event(
        reply_out, actions, out_sugg, rag_sources, route_info, tool_count, v3_path, t_start,
        tool_trace_events, tool_errors, v_flags, leaked, v3_commands, token_tally, generator, message, executed_plan=executed_plan,
    )


async def _stream_react_handoff(
    generator: Any, message: str, safe_history: Optional[List[Dict[str, Any]]], ctx: Dict[str, Any],
    attachments: Any, route_info: Dict[str, Any], token_tally: Dict[str, int],
    suggestions: List[str], t_start: float, read_res: Optional[ExecutionResult] = None,
    executed_plan: Optional[List[Dict[str, Any]]] = None, turn_deadline: Optional[float] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    obs_block = _compact_read_observations(read_res.stepOutputs, max_chars=2500) if (read_res and read_res.stepOutputs) else None
    react_res: Dict[str, Any] = {}
    async for ev in _run_readonly_react_path(generator, message, safe_history, ctx, attachments, route_info, token_tally, initial_observations=obs_block, turn_deadline=turn_deadline):
        if ev.get("type") == "_react_done":
            react_res = ev
        else:
            yield ev
    merged_rag = _dedupe_rag_sources((list(read_res.ragSources) if read_res else []) + list(react_res.get("ragSources") or []))
    wm_key = str(ctx.get("userId") or ctx.get("userEmail") or "").strip().lower()
    if wm_key:
        await asyncio.to_thread(record_turn_working_memory, wm_key, exec_res=read_res, react_calls=react_res.get("seenCalls"))
    prior_trace = format_turn_tool_trace(read_res.stepsExecuted) if read_res else []
    prior_errs = [s["error"] for s in read_res.stepsExecuted if s.get("error")] if read_res else []
    async for ev in _emit_finalized_turn(
        str(react_res.get("reply") or ""), [], suggestions, merged_rag, route_info, int(react_res.get("toolCount") or 0),
        "react_readonly", t_start, prior_trace + list(react_res.get("toolTrace") or []), prior_errs + list(react_res.get("toolErrors") or []),
        [], token_tally, generator, message, executed_plan=executed_plan,
    ):
        yield ev


async def run_quanta_v3_stream(
    generator: Any, message: str, history: Optional[List[Dict[str, str]]] = None,
    context: Optional[Dict[str, Any]] = None, attachments: Optional[List[Dict[str, Any]]] = None,
    academic_memory: Optional[Dict[str, Any]] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Async generator chuẩn Quanta v3.2 Project Brain, tương thích 100% SSE contract của `copilot_agent.py`."""
    ctx = dict(context or {})
    if isinstance(academic_memory, dict) and academic_memory:
        ctx["_academicMemory"] = academic_memory
    if attachments and not ctx.get("_chatAttachments"):
        ctx["_chatAttachments"] = [dict(a) for a in attachments if isinstance(a, dict)]
    is_sim_llm = _is_sim_llm_ctx(ctx)
    if not is_sim_llm and not getattr(generator, "model", None) and hasattr(generator, "_init_model"):
        generator._init_model()

    screen, screen_label = str(ctx.get("currentScreen") or "dashboard"), str(ctx.get("screenLabel") or "Không gian làm việc")
    user_name = str(ctx.get("userName") or "anh/chị")
    user_id, user_email = str(ctx.get("userId") or ctx.get("user_id") or "").strip(), str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    suggestions = _extract_suggestions(message, screen)

    if not is_sim_llm and not getattr(generator, "model", None):
        offline_msg = f"Chào {user_name}! Quanta v3.2 đang chạy ở chế độ Ngoại tuyến tại **{screen_label}**. Vui lòng kiểm tra cấu hình `GEMINI_API_KEY` để kích hoạt đầy đủ bộ não điều phối."
        yield {"type": "chunk", "text": offline_msg}
        yield {
            "type": "done", "reply": offline_msg, "actions": [], "suggestedActions": suggestions, "ragSources": [],
            "routing": {"domains": [], "routeMode": "offline", "toolCount": 0, "v3Path": "offline", "quantaVersion": _QUANTA_RUNTIME_VERSION},
            "telemetry": {"latencyMs": 0, "calledTools": [], "toolErrors": [], "actionTypes": [], "verifierFlags": [], "incidentTriggered": False},
            "usage": {"promptTokens": 0, "completionTokens": 0, "totalTokens": 0, "model": "offline"},
        }
        return

    t_start, token_tally = time.perf_counter(), {"prompt": 0, "completion": 0}
    turn_deadline = time.monotonic() + float(get_model_timeouts().get("quanta_overall_deadline", 65.0))
    safe_history = _sanitize_agent_history(history)
    ctx["_safeHistory"] = token_tally["_safeHistory"] = safe_history
    collected_actions, collected_rag_sources, tool_trace_events, tool_errors, v3_commands, executed_plan = [], [], [], [], [], []
    v3_path, tool_count = "structured_plan", len(V3_TOOLS)
    route_info: Dict[str, Any] = {"domains": list(DOMAINS), "route_mode": "fallback_all"}
    prior_read_res: Optional[ExecutionResult] = None

    try:
        yield {"type": "status", "status": "thinking", "message": "Quanta v3.2 đang phân tích yêu cầu..."}
        session_store = get_flow_session_store()
        user_key = (user_id or user_email or "anonymous").strip().lower()
        confirmed_sid = str(ctx.get("confirmedSessionId") or "").strip()
        paused_session = None
        if confirmed_sid:
            cand = await asyncio.to_thread(session_store.get_session, confirmed_sid)
            if isinstance(cand, dict) and cand.get("status") == "PAUSED" and (not cand.get("userKey") or cand.get("userKey") == user_key):
                paused_session = cand
        if paused_session is None:
            paused_session = await asyncio.to_thread(session_store.get_latest_paused, user_key)
        if paused_session is None:
            from .input_and_entity_guard import is_orphan_cancel_turn
            if is_orphan_cancel_turn(message, ctx):
                async for ev in _emit_finalized_turn("Dạ thao tác trước đó đã được hủy rồi ạ. Thầy/Cô cần hỗ trợ việc khác cứ nhắn em nhé!", [], suggestions, [], route_info, 0, "cancel_noop", t_start, [], [], [], token_tally, generator, message): yield ev
                return

        if paused_session is not None:
            match_status, chosen_item = match_disambiguation_reply(message, paused_session, ctx)
            if match_status == "cancelled":
                await asyncio.to_thread(session_store.mark_status, str(paused_session.get("sessionId") or ""), "CANCELLED")
                async for ev in _emit_finalized_turn("Dạ vâng, em đã hủy thao tác vừa rồi ạ. Thầy/Cô cần hỗ trợ việc khác cứ nhắn em nhé!", [], suggestions, [], route_info, tool_count, "resume_flow", t_start, [], [], [], token_tally, generator, message):
                    yield ev
                return
            if match_status == "matched" and chosen_item is not None:
                if str(paused_session.get("entityType") or "") == "clarify_intent":
                    await asyncio.to_thread(session_store.mark_status, str(paused_session.get("sessionId") or ""), "COMPLETED")
                    resumed = restore_clarify_resume_state(paused_session, chosen_item, message, ctx)
                    message, route_info = resumed["resolvedMessage"], (resumed["routeInfo"] or route_info)
                    prior_read_res, v3_path = resumed["priorReadRes"], "clarify_resume"
                else:
                    snapshot = await build_unified_state_snapshot(ctx, user_id, user_email, include_social=False)
                    status_events: List[Dict[str, Any]] = []
                    exec_res = await PlanExecutor(session_store=session_store).resume_session(
                        paused_session=paused_session, chosen_item=chosen_item, snapshot=snapshot, context=ctx,
                        user_message=message, generator=generator, status_callback=lambda ev: asyncio.sleep(0, result=status_events.append(ev)),
                    )
                    for sev in status_events:
                        yield sev
                    raw_reply = _build_confirmation_reply(exec_res) if exec_res.status == "paused_confirm" else _build_disambiguation_reply(exec_res) if exec_res.status == "paused_disambiguation" else await _render_phase3_reply(generator, message, exec_res, token_tally, sim_llm=is_sim_llm, turn_deadline=turn_deadline)
                    if exec_res.ok:
                        await asyncio.to_thread(record_turn_working_memory, user_key, exec_res=exec_res)
                    trace = format_turn_tool_trace(exec_res.stepsExecuted)
                    async for ev in _emit_finalized_turn(raw_reply, list(exec_res.actions), suggestions, list(exec_res.ragSources), route_info, tool_count, "resume_flow", t_start, trace, [], list(exec_res.v3Commands), token_tally, generator, message):
                        yield ev
                    return
            elif paused_session.get("sessionId"):
                ctx["_supersededClarifySession"] = paused_session; await asyncio.to_thread(session_store.mark_status, str(paused_session.get("sessionId") or ""), "SUPERSEDED")

        if v3_path != "clarify_resume":
            v3_path = "structured_plan"
            route_info, mode_info = await asyncio.gather(
                asyncio.to_thread(route_intent, message, screen, safe_history),
                asyncio.to_thread(classify_execution_mode, message, safe_history, bool(attachments)),
            )
            route_info["executionMode"], route_info["modeSource"] = mode_info.get("mode"), mode_info.get("source")

            wm_casual = (await asyncio.to_thread(get_user_working_memory, user_key, academic_memory)) if not is_sim_llm else {}
            if mode_info.get("mode") == "casual":
                ov_doms = should_prevent_casual_downgrade(message, screen, safe_history, wm_casual, has_paused_clarify=bool(paused_session))
                if ov_doms: mode_info["mode"], route_info["executionMode"], route_info["modeSource"], route_info["domains"] = "action_command", "action_command", "session_state_guard", list(dict.fromkeys(list(route_info.get("domains") or []) + ov_doms))
            if mode_info.get("mode") == "casual":
                tool_count, route_info["route_mode"], route_info["escalationTier"], route_info["selectedToolCount"] = 0, (route_info.get("route_mode") or "casual_onnx"), "tier_0_casual", 0
                sys_casual = build_casual_system_prompt(user_name, format_vietnam_time_context().get("promptLine", ""), working_memory=wm_casual, safe_history=safe_history)
                resp, sim_casual = None, (lambda: simulate_casual_response(message)) if is_sim_llm else None
                async for ev in _call_llm_streamed(generator, sys_casual, generator._build_gemini_contents(message, safe_history, attachments), token_tally=token_tally, sim_response_fn=sim_casual, turn_deadline=turn_deadline, model_role="narrator"):
                    if ev.get("type") == "ping":
                        yield ev
                    elif ev.get("type") == "_llm_result":
                        resp = ev["response"]
                async for ev in _emit_finalized_turn(_extract_text(resp) or f"Chào {user_name}! Em là Quanta, rất vui được hỗ trợ Thầy/Cô hôm nay ạ.", [], suggestions, [], route_info, 0, "casual", t_start, [], [], [], token_tally, generator, message):
                    yield ev
                return

            if mode_info.get("mode") == "readonly_qa":
                async for ev in _stream_react_handoff(generator, message, safe_history, ctx, attachments, route_info, token_tally, suggestions, t_start, turn_deadline=turn_deadline):
                    yield ev
                return

        yield {"type": "status", "status": "planning", "message": "Đang tổng hợp ngữ cảnh & lập kế hoạch thực thi..."}
        snapshot, episodes = await asyncio.gather(
            build_unified_state_snapshot(ctx, user_id, user_email, include_social=False),
            retrieve_episodic_examples(message, domains=route_info.get("domains"), screen=screen, top_k=3),
        )
        relevant_openapi: List[Any] = []
        ep_block, oa_meta = format_episodic_prompt_block(episodes), []
        prior_obs = build_prior_obs_block(prior_read_res, _compact_read_observations)
        planner_sys_native, tool_count = _build_planner_prompt_with_count(snapshot, ep_block, oa_meta, route_info=route_info, user_message=message, native_tool_calling=True, user_role=snapshot.get("role"))
        planner_sys_json = _build_planner_prompt(snapshot, ep_block, oa_meta, route_info=route_info, user_message=message, native_tool_calling=False, user_role=snapshot.get("role"))
        if prior_obs:
            planner_sys_native, planner_sys_json = planner_sys_native + prior_obs, planner_sys_json + prior_obs
        planner_contents = generator._build_gemini_contents(message, safe_history, attachments or ctx.get("_chatAttachments"))
        sim_plan_fn = (lambda: simulate_planner_response(message, snapshot, ctx.get("_simPlan"))) if is_sim_llm else None

        bridge = get_openapi_bridge()
        planner_tools = build_planner_genai_tools(
            None if route_info.get("route_mode") == "fallback_all" else route_info.get("domains"),
            snapshot.get("currentScreen"),
            message,
            route_info.get("route_mode"),
            route_info.get("predicted_tools"),
            bridge,
            relevant_openapi,
            user_role=snapshot.get("role"), route_info=route_info,
        )
        executor, status_events_p2, phase1_mode, plan_obj, read_res = PlanExecutor(session_store=session_store), [], "", None, None
        async def _collect_p2_status(ev: Dict[str, Any]) -> None:
            status_events_p2.append(ev)

        async for ev in run_planner_phase1_loop(
            generator=generator, planner_sys=planner_sys_native, base_contents=planner_contents, planner_tools=planner_tools,
            executor=executor, snapshot=snapshot, ctx=ctx, message=message, token_tally=token_tally,
            sim_plan_fn=sim_plan_fn, executed_plan=executed_plan, status_callback=_collect_p2_status, bridge=bridge, turn_deadline=turn_deadline, initial_read_res=prior_read_res,
        ):
            if ev.get("type") == "ping":
                yield ev
            elif ev.get("type") == "_phase1_done":
                phase1_mode, plan_obj, read_res = str(ev.get("mode") or ""), ev.get("plan"), ev.get("readRes")

        if phase1_mode == "read_then_plan" and isinstance(plan_obj, dict):
            async for ev in _run_read_then_plan_rounds(plan_obj, executor, snapshot, ctx, message, generator, _collect_p2_status, planner_sys_json, planner_contents, token_tally, sim_plan_fn, executed_plan, turn_deadline=turn_deadline):
                if ev.get("type") == "_read_plan_done":
                    plan_obj, read_res = ev["plan"], ev["readRes"]
                else:
                    yield ev
        if read_res is None and prior_read_res is not None:
            read_res = prior_read_res

        read_ok = read_res is None or (read_res.ok and read_res.status == "completed")
        ctrl_mode = (str(plan_obj.get("mode") or "") if isinstance(plan_obj, dict) else "react_readonly") if read_ok else ""
        ctrl_mode, plan_obj, read_res = (await maybe_resolve_group_clarify(ctrl_mode, plan_obj, read_res, ctx, message, generator=generator, planner_sys=planner_sys_native, planner_contents=planner_contents, planner_tools=planner_tools, executor=executor, snapshot=snapshot, token_tally=token_tally, executed_plan=executed_plan, status_callback=_collect_p2_status, bridge=bridge, turn_deadline=turn_deadline, is_sim_llm=is_sim_llm)) if ctrl_mode == "clarify" else (ctrl_mode, plan_obj, read_res)
        ctrl_mode, plan_obj, read_res = (await maybe_discover_and_replan_from_readonly(ctrl_mode, plan_obj, read_res, ctx, message, route_info=route_info, generator=generator, planner_sys=planner_sys_native, planner_contents=planner_contents, planner_tools=planner_tools, executor=executor, snapshot=snapshot, token_tally=token_tally, executed_plan=executed_plan, status_callback=_collect_p2_status, bridge=bridge, turn_deadline=turn_deadline, is_sim_llm=is_sim_llm)) if ctrl_mode == "react_readonly" else (ctrl_mode, plan_obj, read_res)
        exec_res: Any = read_res
        if ctrl_mode == "plan" or (read_res is None and ctrl_mode not in ("refuse", "clarify", "react_readonly")):
            raw_steps = plan_obj.get("steps") if isinstance(plan_obj, dict) and isinstance(plan_obj.get("steps"), list) else []
            executed_plan.extend([s for s in raw_steps if isinstance(s, dict)])
            async for ev in execute_plan_with_bounded_recovery(
                executor=executor, raw_steps=raw_steps, snapshot=snapshot, ctx=ctx, message=message, generator=generator,
                status_callback=_collect_p2_status, read_res=read_res, planner_sys=planner_sys_native, planner_contents=planner_contents,
                planner_tools=planner_tools, token_tally=token_tally, executed_plan=executed_plan, bridge=bridge, is_sim_llm=is_sim_llm, turn_deadline=turn_deadline,
            ):
                if ev.get("type") == "_exec_recovery_done":
                    exec_res, ctrl_mode, plan_obj, read_res = ev["execRes"], str(ev.get("mode") or ""), ev.get("plan"), (ev.get("readRes") or read_res)
                else:
                    yield ev

        for sev in status_events_p2:
            yield sev
        if ctrl_mode in ("refuse", "clarify"):
            txt, acts, out_path, trace, rags = await resolve_control_mode_turn(ctrl_mode, plan_obj, read_res, message, user_key, session_store, route_info, ctx, _prepare_clarify_turn)
            async for ev in _emit_finalized_turn(txt, acts, suggestions, rags, route_info, tool_count, out_path, t_start, trace, [], [], token_tally, generator, message, executed_plan=executed_plan):
                yield ev
            return
        if ctrl_mode == "react_readonly":
            async for ev in _stream_react_handoff(generator, message, safe_history, ctx, attachments, route_info, token_tally, suggestions, t_start, read_res=read_res, executed_plan=executed_plan, turn_deadline=turn_deadline):
                yield ev
            return
        collected_actions, collected_rag_sources, v3_commands = list(exec_res.actions), list(exec_res.ragSources), list(exec_res.v3Commands)
        if exec_res is not None and exec_res.ok:
            await asyncio.to_thread(record_turn_working_memory, user_key, exec_res=exec_res, user_message=message)
        tool_trace_events = format_turn_tool_trace(exec_res.stepsExecuted)
        if exec_res.errorCode:
            tool_errors.append(exec_res.errorCode)

        raw_reply = (
            _build_confirmation_reply(exec_res) if exec_res.status == "paused_confirm"
            else _build_disambiguation_reply(exec_res) if exec_res.status == "paused_disambiguation"
            else f"Dạ em chưa thể thực hiện thao tác này: {_sanitize_user_facing_error(exec_res.errorMessage or exec_res.errorCode)}" if (not exec_res.ok and not collected_actions)
            else await _render_phase3_reply(generator, message, exec_res, token_tally, sim_llm=is_sim_llm, turn_deadline=turn_deadline)
        )
        async for ev in _emit_finalized_turn(raw_reply, collected_actions, suggestions, collected_rag_sources, route_info, tool_count, v3_path, t_start, tool_trace_events, tool_errors, v3_commands, token_tally, generator, message, executed_plan=executed_plan):
            yield ev

    except Exception as exc:
        err_msg, is_quota_429 = format_orchestrator_exception_reply(exc)
        yield {"type": "chunk", "text": err_msg}
        yield _build_done_event(err_msg, collected_actions, suggestions, collected_rag_sources, route_info, tool_count, v3_path, t_start, tool_trace_events, tool_errors + [f"v3_exception:{str(exc)[:80]}"], ["v3_exception"], [], v3_commands, token_tally, generator, message, is_quota_429=is_quota_429)


async def run_quanta_v3(
    generator: Any, message: str, history: Optional[List[Dict[str, str]]] = None,
    context: Optional[Dict[str, Any]] = None, attachments: Optional[List[Dict[str, Any]]] = None,
    academic_memory: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Chạy Quanta v3.2 (non-streaming) và trả về dict chuẩn tương thích `run_copilot_agent`."""
    final_result: Dict[str, Any] = {}
    async for ev in run_quanta_v3_stream(generator=generator, message=message, history=history, context=context, attachments=attachments, academic_memory=academic_memory):
        if ev.get("type") == "done":
            final_result = {k: ev.get(k, [] if k in ("actions", "suggestedActions", "ragSources") else ({} if k in ("usage", "routing", "telemetry") else "")) for k in ("reply", "actions", "suggestedActions", "ragSources", "usage", "routing", "telemetry")}
    return final_result
