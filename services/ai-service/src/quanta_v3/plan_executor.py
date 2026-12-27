# -*- coding: utf-8 -*-
"""
Quanta v3.2 — Left-Brain Deterministic Plan Executor (`plan_executor.py`):
- Thực thi hợp nhất 100% qua Dynamic Execution Plans (`mode: "plan"` / `read_then_plan`).
- Variable binding tất định (`resolve_args`: `$s1.field`, `$s1.items[0].id`, `$s2.url`).
- Hỗ trợ `allow_disambiguation=False` & `initial_rag_sources` cho vòng đọc đa nhịp, luôn kiểm
  `check_plan_preconditions(..., known_step_outputs=...)` khi `enforce_preconditions=True`.
- Re-export đầy đủ các symbol từ `flow_session_store`, `plan_healer`, `v3_command_normalizer`.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional
from uuid import uuid4

try:
    from .executors.common import parse_bool_arg, strip_accents
    from .flow_session_store import FlowSessionStore, _format_disambiguation_choices, _try_narrow_unique, get_flow_session_store, match_disambiguation_reply
    from .openapi_bridge import get_openapi_bridge
    from .plan_healer import (
        _auto_heal_exam_ui_pipeline, _auto_heal_missing_lookup_steps, _detect_confirmation_requirement,
        _detect_export_fmt, _has_downstream_item_ref, _is_book_grounded_in_message, _make_wait_bank_step, _make_wait_review_step,
    )
    from .state_snapshot import check_plan_preconditions
    from .planner_recovery import make_step_trace_entry; from .group_and_workflow_guard import enrich_confirm_args_from_context
    from .tools_catalog import V3_TOOL_STATUS_LABELS, execute_v3_tool
    from .v3_command_normalizer import _infer_openapi_sync_target, _normalize_v3_command, cmd_map
    from .plan_step_helpers import advance_active_screen, build_step_execution_context, enrich_multi_step_confirm_meta
except ImportError:
    from src.quanta_v3.plan_step_helpers import advance_active_screen, build_step_execution_context, enrich_multi_step_confirm_meta  # type: ignore
    from src.quanta_v3.executors.common import parse_bool_arg, strip_accents
    from src.quanta_v3.flow_session_store import FlowSessionStore, _format_disambiguation_choices, _try_narrow_unique, get_flow_session_store, match_disambiguation_reply
    from src.quanta_v3.openapi_bridge import get_openapi_bridge
    from src.quanta_v3.plan_healer import (
        _auto_heal_exam_ui_pipeline, _auto_heal_missing_lookup_steps, _detect_confirmation_requirement,
        _detect_export_fmt, _has_downstream_item_ref, _is_book_grounded_in_message, _make_wait_bank_step, _make_wait_review_step,
    )
    from src.quanta_v3.state_snapshot import check_plan_preconditions
    from src.quanta_v3.planner_recovery import make_step_trace_entry; from src.quanta_v3.group_and_workflow_guard import enrich_confirm_args_from_context
    from src.quanta_v3.tools_catalog import V3_TOOL_STATUS_LABELS, execute_v3_tool
    from src.quanta_v3.v3_command_normalizer import _infer_openapi_sync_target, _normalize_v3_command, cmd_map

_DISAMBIGUATABLE_TOOLS = {"qgroup.findContacts", "doc.list", "exam.list", "forum.listPosts", "studyGroup.list"}
_VAR_EXACT_RE = re.compile(r"^\$([a-zA-Z0-9_]+)\.(.+)$")
_VAR_EMBED_RE = re.compile(r"\$([a-zA-Z0-9_]+)\.([a-zA-Z0-9_.\[\]-]+)")
_SEGMENT_RE = re.compile(r"([a-zA-Z0-9_]+)|\[(-?\d+)\]")
_JSONPATH_FILTER_RE = re.compile(r"^([a-zA-Z0-9_.\[\]-]+)\[\?\(@\.([a-zA-Z0-9_]+)\s*(?:==|includes|contains|~=|in)\s*['\"]([^'\"]+)['\"]\)\](.*)$")
_strip_accents = strip_accents


def _hook(name: str, fallback: Any) -> Any:
    """Tra cứu động trên namespace `plan_executor` để `mock.patch('src.quanta_v3.plan_executor.<name>')` luôn có hiệu lực."""
    mod = sys.modules.get(__name__)
    return getattr(mod, name, fallback) if mod is not None else fallback


class VariableResolutionError(ValueError):
    """Lỗi khi biến `$step.path` không giải được từ kết quả các bước trước."""


def _resolve_var_path(step_outputs: Dict[str, Any], step_id: str, path_expr: str) -> Any:
    if step_id not in step_outputs:
        raise VariableResolutionError(f"Không tìm thấy kết quả bước '${step_id}' để gán biến.")
    expr = path_expr.strip()
    jp_m = _JSONPATH_FILTER_RE.match(expr)
    if jp_m:
        base_expr, field_name, needle, tail_expr = jp_m.groups()
        arr = _resolve_var_path(step_outputs, step_id, base_expr)
        if isinstance(arr, list) and arr:
            needle_norm = strip_accents(needle)
            picked = next((it for it in reversed(arr) if isinstance(it, dict) and needle_norm in strip_accents(str(it.get(field_name) or ""))), arr[-1])
            tail = (tail_expr or "").strip()
            return _resolve_var_path({"__jp_tmp": picked}, "__jp_tmp", tail.lstrip(".")) if tail else picked
    cur, pos = step_outputs[step_id], 0
    while pos < len(expr):
        if expr[pos] == ".":
            pos += 1
            continue
        m = _SEGMENT_RE.match(expr, pos)
        if not m:
            raise VariableResolutionError(f"Cú pháp biến không hợp lệ: '${step_id}.{expr}'")
        key, idx_str = m.group(1), m.group(2)
        if key is not None:
            if isinstance(cur, dict) and key in cur:
                cur = cur[key]
            else:
                raise VariableResolutionError(f"Thiếu trường '{key}' trong kết quả '${step_id}.{expr}'.")
        else:
            idx = int(idx_str)
            if isinstance(cur, list) and len(cur) > 0:
                if idx < 0:
                    adj = len(cur) + idx
                    cur = cur[adj] if 0 <= adj < len(cur) else cur[-1]
                elif 0 <= idx < len(cur):
                    cur = cur[idx]
                elif isinstance(step_outputs.get(step_id), dict) and step_outputs[step_id].get("resolvedByUser"):
                    cur = cur[0]
                else:
                    raise VariableResolutionError(f"Chỉ số [{idx}] ngoài phạm vi trong '${step_id}.{expr}'.")
            else:
                raise VariableResolutionError(f"Chỉ số [{idx}] ngoài phạm vi trong '${step_id}.{expr}'.")
        pos = m.end()
    return cur


def resolve_args(args: Any, step_outputs: Dict[str, Any]) -> Any:
    """Giải tham số đệ quy thay thế toàn bộ biểu thức `$step.field` hoặc `$step.items[0].id` từ kết quả bước trước."""
    if isinstance(args, dict):
        return {k: resolve_args(v, step_outputs) for k, v in args.items()}
    if isinstance(args, list):
        return [resolve_args(item, step_outputs) for item in args]
    if isinstance(args, str):
        stripped = args.strip()
        if _JSONPATH_FILTER_RE.match(stripped.lstrip("$").split(".", 1)[-1] if stripped.startswith("$") and "." in stripped else ""):
            m_jp = re.match(r"^\$([a-zA-Z0-9_]+)\.(.+)$", stripped)
            if m_jp:
                return _resolve_var_path(step_outputs, m_jp.group(1), m_jp.group(2))
        exact = _VAR_EXACT_RE.match(stripped)
        if exact and " " not in stripped and "$" not in exact.group(2):
            return _resolve_var_path(step_outputs, exact.group(1), exact.group(2))
        return _VAR_EMBED_RE.sub(lambda m: str(val) if (val := _resolve_var_path(step_outputs, m.group(1), m.group(2))) is not None else "", args)
    return args


def _dedup_rag_sources(sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen: set = set()
    for src in sources:
        if not isinstance(src, dict):
            continue
        doc_key = str(src.get("documentId") or src.get("docId") or src.get("documentName") or "")
        page_key = str(src.get("pageNumber") or src.get("page") or "")
        snip_key = str(src.get("snippet") or src.get("text") or src.get("excerpt") or "")[:80]
        key = (doc_key, page_key, snip_key) if (doc_key or page_key or snip_key) else (json.dumps(src, sort_keys=True, ensure_ascii=False),)
        if key not in seen:
            seen.add(key)
            out.append(src)
    return out


def _enrich_known_outputs(step_outputs: Dict[str, Any], initial_executed: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    tool_map = {str(s["id"]): str(s["tool"]) for s in (initial_executed or []) if isinstance(s, dict) and s.get("id") and s.get("tool")}
    if not tool_map:
        return step_outputs
    return {k: ({**v, "_tool": tool_map[k]} if isinstance(v, dict) and k in tool_map and "_tool" not in v and "tool" not in v else v) for k, v in step_outputs.items()}


def _collect_step_actions(tool_name: str, out: Dict[str, Any], norm_cmd: Optional[Dict[str, Any]], actions: List[Dict[str, Any]], v3_commands: List[Dict[str, Any]]) -> None:
    if isinstance(out.get("action"), dict):
        act_obj = dict(out["action"])
        if norm_cmd and act_obj.get("type") == "virtual_hands" and isinstance(act_obj.get("data"), dict):
            act_data = {**act_obj["data"], "v3Command": norm_cmd}
            if act_data.get("actionType") == "v3_command":
                act_data["commandId"], act_data["params"] = norm_cmd["commandId"], norm_cmd["params"]
            act_obj["data"] = act_data
        actions.append(act_obj)
    elif norm_cmd and tool_name.startswith("api."):
        actions.append({
            "type": "virtual_hands",
            "data": {
                "targetScreen": norm_cmd["targetScreen"], "actionType": "v3_command",
                "targetName": norm_cmd.get("label") or tool_name,
                "intentSummary": norm_cmd.get("label") or f"Đồng bộ thao tác {norm_cmd['syncDomain']}",
                "commandId": norm_cmd["commandId"], "params": norm_cmd["params"],
                "payload": {"commandId": norm_cmd["commandId"], "params": norm_cmd["params"], "syncDomain": norm_cmd["syncDomain"], "deltaPayload": norm_cmd["deltaPayload"]},
                "v3Command": norm_cmd,
            },
        })
    if isinstance(out.get("actions"), list):
        actions.extend([a for a in out["actions"] if isinstance(a, dict)])
    if norm_cmd:
        v3_commands.append(norm_cmd)


@dataclass
class ExecutionResult:
    """Kết quả tất định từ PlanExecutor để Phase 3 thuyết minh trung thực."""

    ok: bool
    status: str  # completed | paused_confirm | paused_disambiguation | blocked_precondition | failed
    flowId: str = ""
    errorCode: str = ""
    errorMessage: str = ""
    stepsExecuted: List[Dict[str, Any]] = field(default_factory=list)
    stepOutputs: Dict[str, Any] = field(default_factory=dict)
    actions: List[Dict[str, Any]] = field(default_factory=list)
    v3Commands: List[Dict[str, Any]] = field(default_factory=list)
    ragSources: List[Dict[str, Any]] = field(default_factory=list)
    pausedSession: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class PlanExecutor:
    """Engine thực thi tất định hợp nhất cho Dynamic Execution Plans."""

    def __init__(self, session_store: Optional[FlowSessionStore] = None) -> None:
        self.session_store = session_store or _hook("get_flow_session_store", get_flow_session_store)()

    async def resume_session(
        self,
        paused_session: Dict[str, Any],
        chosen_item: Dict[str, Any],
        snapshot: Dict[str, Any],
        context: Optional[Dict[str, Any]],
        user_message: str,
        generator: Any = None,
        status_callback: Any = None,
    ) -> ExecutionResult:
        sid = str(paused_session.get("sessionId") or "")
        paused_step_id = str(paused_session.get("pausedStepId") or "s1")
        remaining_steps = list(paused_session.get("remainingSteps") or [])
        step_outputs = dict(paused_session.get("stepOutputs") or {})
        if paused_session.get("confirmRequired"):
            if remaining_steps and isinstance(remaining_steps[0], dict):
                remaining_steps[0] = {**remaining_steps[0], "_confirmed": True}
        else:
            step_outputs[paused_step_id] = {"ok": True, "id": str(chosen_item.get("id") or ""), "items": [chosen_item], "url": "", "error": "", "resolvedByUser": True}
        await asyncio.to_thread(self.session_store.mark_status, sid, "RESUMED")

        res = await self.execute_plan(
            steps=remaining_steps, snapshot=snapshot, context=context,
            user_message=paused_session.get("originalQuery") or user_message, generator=generator,
            flow_id=str(paused_session.get("flowId") or ""), initial_step_outputs=step_outputs,
            initial_actions=list(paused_session.get("actions") or []),
            initial_commands=list(paused_session.get("v3Commands") or []),
            initial_executed=list(paused_session.get("stepsExecuted") or []),
            initial_rag_sources=list(paused_session.get("ragSources") or []),
            status_callback=status_callback, enforce_preconditions=False,
        )
        if res.ok and sid:
            await asyncio.to_thread(self.session_store.mark_status, sid, "COMPLETED")
        return res

    async def execute_plan(
        self,
        steps: List[Dict[str, Any]],
        snapshot: Dict[str, Any],
        context: Optional[Dict[str, Any]],
        user_message: str,
        generator: Any = None,
        flow_id: str = "",
        initial_step_outputs: Optional[Dict[str, Any]] = None,
        initial_actions: Optional[List[Dict[str, Any]]] = None,
        initial_commands: Optional[List[Dict[str, Any]]] = None,
        initial_executed: Optional[List[Dict[str, Any]]] = None,
        initial_rag_sources: Optional[List[Dict[str, Any]]] = None,
        status_callback: Any = None,
        allow_disambiguation: bool = True,
        enforce_preconditions: bool = True,
    ) -> ExecutionResult:
        step_outputs: Dict[str, Any] = dict(initial_step_outputs or {})
        actions: List[Dict[str, Any]] = list(initial_actions or [])
        v3_commands: List[Dict[str, Any]] = list(initial_commands or [])
        rag_sources: List[Dict[str, Any]] = _dedup_rag_sources(list(initial_rag_sources or []))
        executed_trace: List[Dict[str, Any]] = list(initial_executed or [])
        user_key = str((snapshot or {}).get("userId") or (snapshot or {}).get("userEmail") or "anonymous").strip().lower()

        def _result(ok: bool, status: str, error_code: str = "", error_msg: str = "", paused: Optional[Dict[str, Any]] = None) -> ExecutionResult:
            return ExecutionResult(
                ok=ok, status=status, flowId=flow_id, errorCode=error_code, errorMessage=error_msg,
                stepsExecuted=executed_trace, stepOutputs=step_outputs, actions=actions,
                v3Commands=v3_commands, ragSources=rag_sources, pausedSession=paused,
            )

        if not steps:
            return _result(False, "failed", "EMPTY_PLAN", "Kế hoạch thực thi không có bước nào.")

        ctx_safe, consumed_confirm_sid = context or {}, False
        initial_screen = str(ctx_safe.get("currentScreen") or (snapshot or {}).get("currentScreen") or "").strip()
        active_screen = initial_screen
        steps = self._auto_heal_missing_lookup_steps(steps, step_outputs, user_message, snapshot=snapshot)
        if enforce_preconditions:
            pre = _hook("check_plan_preconditions", check_plan_preconditions)(steps, snapshot, known_step_outputs=_enrich_known_outputs(step_outputs, initial_executed), user_message=user_message)
            if not pre.get("ok"):
                return _result(False, "blocked_precondition", str(pre.get("errorCode") or "PRECONDITION_FAILED"), str(pre.get("message") or "Không đủ điều kiện thực hiện kế hoạch."))

        for idx, raw_step in enumerate(steps):
            if not isinstance(raw_step, dict):
                continue
            step_id = str(raw_step.get("id") or f"s{idx + 1}").strip()
            tool_name = str(raw_step.get("tool") or "").strip()
            raw_args = dict(raw_step.get("args") or {})

            try:
                resolved_args = resolve_args(raw_args, step_outputs)
            except VariableResolutionError as exc:
                miss_m = re.search(r"\$([a-zA-Z0-9_]+)", str(raw_args))
                prior_out = step_outputs.get(miss_m.group(1)) if miss_m else None
                empty_items = isinstance(prior_out, dict) and isinstance(prior_out.get("items"), list) and len(prior_out["items"]) == 0
                return _result(False, "failed", "VARIABLE_BINDING_ERROR", "Không tìm thấy dữ liệu phù hợp ở bước tra cứu trước để thực hiện tiếp thao tác." if empty_items else str(exc))

            resolved_args = enrich_confirm_args_from_context(tool_name, resolved_args, step_outputs, snapshot)
            confirm_meta = self._detect_confirmation_requirement(tool_name, resolved_args)
            if confirm_meta is not None:
                confirm_meta = enrich_multi_step_confirm_meta(confirm_meta, steps[idx:], step_outputs, snapshot, self._detect_confirmation_requirement, resolve_args_fn=resolve_args)
                has_step_confirm = bool(raw_step.get("_confirmed"))
                has_ctx_confirm = bool(ctx_safe.get("confirmedSessionId")) and not consumed_confirm_sid
                if has_ctx_confirm and not has_step_confirm:
                    consumed_confirm_sid = True
                if not (has_step_confirm or has_ctx_confirm):
                    sid = uuid4().hex[:16]
                    prior_acts = list(actions)
                    actions.append({"type": "confirmation_required", "data": {"sessionId": sid, **confirm_meta, "toolName": tool_name, "confirmLabel": "Xác nhận thực hiện", "cancelLabel": "Hủy bỏ"}})
                    paused_payload = {
                        "sessionId": sid, "userKey": user_key, "status": "PAUSED", "confirmRequired": True, "pauseKind": "confirm",
                        **confirm_meta, "toolName": tool_name, "flowId": flow_id, "originalQuery": user_message,
                        "pausedStepId": step_id, "remainingSteps": steps[idx:], "stepOutputs": step_outputs,
                        "actions": prior_acts, "v3Commands": v3_commands, "stepsExecuted": executed_trace, "ragSources": rag_sources,
                    }
                    await asyncio.to_thread(self.session_store.save_session, paused_payload)
                    return _result(True, "paused_confirm", paused=paused_payload)

            if callable(status_callback):
                try:
                    await status_callback({"type": "status", "status": "tool_call", "tool": tool_name, "message": V3_TOOL_STATUS_LABELS.get(tool_name, f"Đang thực thi {tool_name}...")})
                except Exception:
                    pass

            step_ctx = build_step_execution_context(
                context, tool_name=tool_name, steps=steps, idx=idx,
                step_outputs=step_outputs, initial_executed=initial_executed,
                rag_sources=rag_sources, active_screen=active_screen, initial_screen=initial_screen,
            )
            if tool_name.startswith("api."):
                out = await _hook("get_openapi_bridge", get_openapi_bridge)().execute_tool(tool_name, resolved_args, context=step_ctx)
            else:
                out = await _hook("execute_v3_tool", execute_v3_tool)(tool_name, resolved_args, context=step_ctx, user_message=user_message, generator=generator)

            step_outputs[step_id] = out
            executed_trace.append(make_step_trace_entry(step_id, tool_name, resolved_args, out))
            if out.get("rag_sources"):
                rag_sources = _dedup_rag_sources(rag_sources + [s for s in out["rag_sources"] if isinstance(s, dict)])
            if not out.get("ok"):
                return _result(False, "failed", str(out.get("error") or "TOOL_EXECUTION_FAILED"), str(out.get("hint") or out.get("error") or f"Bước {step_id} ({tool_name}) thất bại."))

            needs_disamb = bool(raw_step.get("disambiguate")) or (tool_name in _DISAMBIGUATABLE_TOOLS and _has_downstream_item_ref(steps, idx, step_id))
            if allow_disambiguation and needs_disamb:
                items = out.get("items") if isinstance(out.get("items"), list) else []
                if len(items) == 0:
                    q_label = str(raw_step.get("queryLabel") or resolved_args.get("query") or resolved_args.get("keyword") or "").strip()
                    return _result(False, "failed", "ENTITY_NOT_FOUND", f"Không tìm thấy dữ liệu nào khớp '{q_label}' trong hệ thống." if q_label else "Không tìm thấy đối tượng phù hợp.")
                narrowed = self._try_narrow_unique(items, resolved_args, out, user_message)
                if len(narrowed) == 1:
                    out["items"], out["id"] = narrowed, str(narrowed[0].get("id") or "")
                    step_outputs[step_id] = out
                elif len(narrowed) >= 2:
                    entity_type = str(raw_step.get("entityType") or tool_name)
                    choices = _format_disambiguation_choices(entity_type, narrowed)
                    session_id = uuid4().hex[:16]
                    q_txt = str(raw_step.get("queryLabel") or resolved_args.get("query") or resolved_args.get("keyword") or "")
                    actions.append({"type": "disambiguation_choices", "data": {"sessionId": session_id, "stepId": step_id, "entityType": entity_type, "query": q_txt, "prompt": f"Tìm thấy {len(choices)} kết quả phù hợp. Thầy/Cô muốn chọn mục nào để tiếp tục?", "choices": choices}})
                    paused_payload = {
                        "sessionId": session_id, "userKey": user_key, "status": "PAUSED", "flowId": flow_id,
                        "originalQuery": user_message, "pausedStepId": step_id, "entityType": entity_type, "choices": choices,
                        "remainingSteps": steps[idx + 1 :], "stepOutputs": step_outputs, "actions": actions[:-1],
                        "v3Commands": v3_commands, "stepsExecuted": executed_trace, "ragSources": rag_sources,
                    }
                    await asyncio.to_thread(self.session_store.save_session, paused_payload)
                    return _result(True, "paused_disambiguation", paused=paused_payload)

            norm_cmd = self._normalize_v3_command(tool_name, resolved_args, out)
            active_screen = advance_active_screen(active_screen, tool_name, resolved_args, out, norm_cmd)
            _collect_step_actions(tool_name, out, norm_cmd, actions, v3_commands)

        return _result(True, "completed")

    @staticmethod
    def _normalize_v3_command(tool_name: str, resolved_args: Dict[str, Any], out: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return _normalize_v3_command(tool_name, resolved_args, out, bridge_getter=lambda: _hook("get_openapi_bridge", get_openapi_bridge)())

    @staticmethod
    def _infer_openapi_sync_target(service_name: str, path: str):
        return _infer_openapi_sync_target(service_name, path)

    @staticmethod
    def _detect_confirmation_requirement(tool_name: str, args: Dict[str, Any]) -> Optional[Dict[str, str]]:
        return _detect_confirmation_requirement(tool_name, args, bridge_getter=lambda: _hook("get_openapi_bridge", get_openapi_bridge)())

    @staticmethod
    def _try_narrow_unique(items: List[Dict[str, Any]], resolved_args: Dict[str, Any], tool_out: Dict[str, Any], _user_message: str = "") -> List[Dict[str, Any]]:
        return _try_narrow_unique(items, resolved_args, tool_out, _user_message)

    @staticmethod
    def _auto_heal_missing_lookup_steps(steps: List[Dict[str, Any]], initial_step_outputs: Dict[str, Any], user_message: str, snapshot: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        return _auto_heal_missing_lookup_steps(steps, initial_step_outputs, user_message, snapshot=snapshot)

    @staticmethod
    def _auto_heal_exam_ui_pipeline(steps: List[Dict[str, Any]], user_message: str) -> List[Dict[str, Any]]:
        return _auto_heal_exam_ui_pipeline(steps, user_message)
