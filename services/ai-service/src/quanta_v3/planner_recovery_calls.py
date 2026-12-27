# -*- coding: utf-8 -*-
"""Planner fn_call partitioning, deduplication, response capping, and replan."""
from __future__ import annotations
import asyncio, json, time
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Sequence, Tuple
from uuid import uuid4
from google.genai import types

_PLANNER_CTRL_MAP = {
    "__planner_refuse__": ("refuse", lambda a: {"mode": "refuse", "reason": str(a.get("reason") or "POLICY_REFUSAL"), "user_message": str(a.get("user_message") or "").strip()}),
    "__planner_clarify__": ("clarify", lambda a: {"mode": "clarify", "question": str(a.get("question") or "").strip(), "options": a.get("options") if isinstance(a.get("options"), list) else []}),
    "__planner_react_readonly__": ("react_readonly", lambda _a: {"mode": "react_readonly"}),
}


_PER_TOOL_CAP_EXEMPT = frozenset({"doc.readPages"})


def normalize_planner_fn_name(raw_name: Any) -> str:
    """Chuẩn hóa tên hàm Phase 1 (bóc dấu `:` thừa ở đuôi và tiền tố namespace nếu có)."""
    raw = str(raw_name or "").strip().rstrip(":").strip()
    return raw.split(":")[-1].strip() if ":" in raw else raw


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
    max_per_tool: int = 2,
) -> Tuple[List[Dict[str, Any]], List[str], List[Dict[str, Any]], List[str]]:
    """Tách các lệnh đọc mới (`fresh`) và lệnh đọc trùng/vượt trần theo tool (`dup`) để không đánh DB lặp lại."""
    fresh_steps: List[Dict[str, Any]] = []
    fresh_raws: List[str] = []
    dup_steps: List[Dict[str, Any]] = []
    dup_raws: List[str] = []
    local_seen: set[Tuple[str, str]] = set()
    tool_counts: Dict[str, int] = {}
    for prev_tool, _ in seen_calls:
        tool_counts[prev_tool] = tool_counts.get(prev_tool, 0) + 1
    for st, rn in zip(batch_steps, raw_fc_names):
        t_name = str(st.get("tool") or "").strip()
        sig = _canonical_call_sig(t_name, st.get("args") or {})
        over_cap = (
            max_per_tool > 0
            and t_name not in _PER_TOOL_CAP_EXEMPT
            and tool_counts.get(t_name, 0) >= max_per_tool
        )
        if sig in seen_calls or sig in local_seen or over_cap:
            dup_steps.append(st)
            dup_raws.append(rn)
        else:
            local_seen.add(sig)
            tool_counts[t_name] = tool_counts.get(t_name, 0) + 1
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

canonical_call_sig = _canonical_call_sig
