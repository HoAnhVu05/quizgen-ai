# -*- coding: utf-8 -*-
"""
Quanta v3.2 — Read-Only ReAct & Multi-Round Read-Then-Plan Engine (`react_readonly.py`):
- Stream LLM calls kèm heartbeat ping 4s (`_call_llm_streamed`) & runtime namespace hooks.
- Kiểm soát chỉ đọc (`is_readonly_step`: `READ_TOOL_NAMES`, `READONLY_ACTION_ALLOWLIST`, OpenAPI `GET`).
- Path 2 Read-Only ReAct loop (`_run_readonly_react_path`, tối đa `MAX_REACT_STEPS`).
- Vòng đọc đa nhịp có điều kiện dừng (`_run_read_then_plan_rounds`): `r{k}_` step ID prefix,
  `allow_disambiguation=False`, `initial_rag_sources`, cycle + 2-round no-progress guard,
  `QUANTA_MAX_READ_PLAN_ROUNDS` / `QUANTA_READ_PLAN_TIME_BUDGET_SEC`, và JSON compaction an toàn.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Set, Tuple

from google.genai import types

try:
    from ..copilot_router import DOMAINS
    from ..vn_lunar_calendar import format_vietnam_time_context
except (ImportError, ValueError):
    try:
        from src.copilot_router import DOMAINS
        from src.vn_lunar_calendar import format_vietnam_time_context
    except ImportError:
        from copilot_router import DOMAINS
        from vn_lunar_calendar import format_vietnam_time_context

try:
    from .llm_runtime import _accepts_kwarg, _extract_function_calls, _extract_text, _generate_step_with_fallback, _proto_to_python, _sanitize_for_proto
    from .llm_sim import simulate_react_readonly_step
    from .openapi_bridge import get_openapi_bridge
    from .plan_executor import ExecutionResult; from .planner_prompt import _build_closed_world_ui_facts, _compact_read_observations, _parse_json_object; from .planner_recovery import canonical_call_sig, guard_ambiguous_round2_write
    from .state_snapshot import build_unified_state_snapshot
    from .tools_catalog import READONLY_ACTION_ALLOWLIST, READ_TOOL_NAMES, V3_TOOL_STATUS_LABELS, _normalize_legacy_name, execute_v3_tool, get_v3_tool_declarations
except ImportError:
    from src.quanta_v3.llm_runtime import _accepts_kwarg, _extract_function_calls, _extract_text, _generate_step_with_fallback, _proto_to_python, _sanitize_for_proto
    from src.quanta_v3.llm_sim import simulate_react_readonly_step
    from src.quanta_v3.openapi_bridge import get_openapi_bridge
    from src.quanta_v3.plan_executor import ExecutionResult; from src.quanta_v3.planner_prompt import _build_closed_world_ui_facts, _compact_read_observations, _parse_json_object; from src.quanta_v3.planner_recovery import canonical_call_sig, guard_ambiguous_round2_write
    from src.quanta_v3.state_snapshot import build_unified_state_snapshot
    from src.quanta_v3.tools_catalog import READONLY_ACTION_ALLOWLIST, READ_TOOL_NAMES, V3_TOOL_STATUS_LABELS, _normalize_legacy_name, execute_v3_tool, get_v3_tool_declarations

MAX_REACT_STEPS = 6
_ORCH_MOD = f"{__package__}.orchestrator" if __package__ else "src.quanta_v3.orchestrator"


def _orch_hook(attr: str, default: Any) -> Any:
    """Tra cứu hàm trong namespace `orchestrator` để giữ tương thích `mock.patch('src.quanta_v3.orchestrator.*')`."""
    mod = sys.modules.get(_ORCH_MOD) or sys.modules.get("src.quanta_v3.orchestrator")
    return getattr(mod, attr, default) if mod is not None else default


def _is_sim_llm_ctx(ctx: Optional[Dict[str, Any]]) -> bool:
    """Chỉ bật LLM giả lập khi env QUANTA_ALLOW_SIM_LLM=true và request đã được xác thực cờ _sim_llm."""
    allow = os.getenv("QUANTA_ALLOW_SIM_LLM", "").strip().lower() in ("1", "true", "yes")
    return bool(allow and isinstance(ctx, dict) and ctx.get("_sim_llm") is True)


async def _call_llm_streamed(
    generator: Any, system_instruction: str, contents: List[Any],
    tools: Any = None, tool_mode: Optional[str] = None, token_tally: Optional[Dict[str, int]] = None,
    sim_response_fn: Optional[Callable[[], Any]] = None, fast_json: bool = False,
    response_mime_type: Optional[str] = None, thinking_budget: Optional[int] = None, turn_deadline: Optional[float] = None,
    thinking_level: Optional[str] = None, model_role: Optional[str] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Chạy `_generate_step_with_fallback` trong thread pool kèm ping heartbeat mỗi 4s."""
    if sim_response_fn is not None:
        resp = sim_response_fn()
        um = getattr(resp, "usage_metadata", None)
        if um is not None and token_tally is not None:
            token_tally["prompt"] = int(token_tally.get("prompt") or 0) + int(getattr(um, "prompt_token_count", 0) or 0)
            token_tally["completion"] = int(token_tally.get("completion") or 0) + int(getattr(um, "candidates_token_count", 0) or 0)
        yield {"type": "_llm_result", "response": resp}
        return

    extra = {k: v for k, v in (("fast_json", fast_json or None), ("response_mime_type", response_mime_type), ("thinking_budget", thinking_budget)) if v is not None}
    gen_fn = _orch_hook("_generate_step_with_fallback", _generate_step_with_fallback)
    if turn_deadline is not None and _accepts_kwarg(gen_fn, "turn_deadline"):
        extra["turn_deadline"] = turn_deadline
    for _k, _v in (("thinking_level", thinking_level), ("model_role", model_role)):
        if _v is not None and _accepts_kwarg(gen_fn, _k):
            extra[_k] = _v
    task = asyncio.create_task(asyncio.to_thread(gen_fn, generator, system_instruction, contents, tools, tool_mode, token_tally, **extra))
    while not task.done():
        done_set, _ = await asyncio.wait({task}, timeout=4.0)
        if not done_set:
            yield {"type": "ping"}
    yield {"type": "_llm_result", "response": task.result()}


def is_readonly_step(tool_name: str, args: Optional[Dict[str, Any]] = None, bridge: Any = None) -> bool:
    """Kiểm tra 1 bước có thuần chỉ đọc không (`READ_TOOL_NAMES`, `READONLY_ACTION_ALLOWLIST`, OpenAPI `GET`)."""
    t_norm = _normalize_legacy_name(str(tool_name or "").strip())
    if not t_norm:
        return False
    if t_norm in READ_TOOL_NAMES or t_norm == "exam.inspect":
        return True
    allowed_sub = READONLY_ACTION_ALLOWLIST.get(t_norm)
    if allowed_sub is not None:
        return str(((args or {}).get("action") or (args or {}).get("mode") or "")).strip().lower() in allowed_sub
    if t_norm.startswith("api."):
        br = bridge if bridge is not None else _orch_hook("get_openapi_bridge", get_openapi_bridge)()
        spec = br.get_tool_spec(t_norm)
        return spec is not None and str(getattr(spec, "method", "") or "").upper() == "GET"
    return False


def _rewrite_intra_round_refs(obj: Any, pattern: re.Pattern[str], id_map: Dict[str, str]) -> Any:
    if isinstance(obj, str):
        return pattern.sub(lambda m: f"${{{id_map[m.group(1)]}}}" if m.group(1) else f"${id_map[m.group(2)]}", obj)
    if isinstance(obj, list):
        return [_rewrite_intra_round_refs(x, pattern, id_map) for x in obj]
    if isinstance(obj, dict):
        return {k: _rewrite_intra_round_refs(v, pattern, id_map) for k, v in obj.items()}
    return obj


def _prefix_round_steps(raw_steps: List[Any], round_num: int) -> List[Dict[str, Any]]:
    prefix, id_map, staged = f"r{round_num}_", {}, []
    for idx, st in enumerate(raw_steps):
        if not isinstance(st, dict):
            continue
        orig_id = str(st.get("id") or f"s{idx + 1}").strip()
        new_id = orig_id if orig_id.startswith(prefix) else f"{prefix}{orig_id}"
        if new_id != orig_id:
            id_map[orig_id] = new_id
        staged.append({**st, "id": new_id, "args": dict(st.get("args") or {})})
    if not id_map:
        return staged
    joined = "|".join(re.escape(k) for k in sorted(id_map.keys(), key=len, reverse=True))
    pat = re.compile(rf"\$\{{({joined})\}}|\$({joined})(?=$|\.|\[)")
    return [{**st, "args": _rewrite_intra_round_refs(st["args"], pat, id_map)} for st in staged]


def _extract_evidence_keys(out: Any) -> Set[str]:
    keys: Set[str] = set()
    if not isinstance(out, dict) or not out.get("ok"):
        return keys
    if out.get("id"):
        keys.add(f"id:{out['id']}")
    if out.get("url"):
        keys.add(f"url:{out['url']}")
    for it in (out.get("items") or []):
        if isinstance(it, dict):
            sig = it.get("id") or it.get("document_id") or it.get("url") or it.get("title") or it.get("name") or str(it.get("excerpt") or it.get("text") or "")[:80]
            keys.add(f"it:{sig}" if sig else f"it:{json.dumps(it, sort_keys=True, ensure_ascii=False)[:80]}")
        elif it:
            keys.add(f"it:{str(it)[:80]}")
    for src in (out.get("rag_sources") or []):
        if isinstance(src, dict):
            keys.add(f"rag:{src.get('documentName')}:{src.get('pageNumber')}")
    for k in ("profile", "subscription", "order", "tokenQuota", "data"):
        if out.get(k):
            keys.add(f"{k}:{json.dumps(out[k], sort_keys=True, ensure_ascii=False)[:80]}")
    return keys


def _read_num_env(name: str, default: float, cast: Any) -> Any:
    try:
        val = cast(os.getenv(name, str(default)) or default)
        return val if val > 0 else default
    except (TypeError, ValueError):
        return default


async def _build_react_sys_instruction(
    message: str, ctx: Dict[str, Any], domains: List[str], initial_observations: Optional[str] = None,
) -> str:
    screen, screen_label = str(ctx.get("currentScreen") or "dashboard"), str(ctx.get("screenLabel") or "Không gian làm việc")
    user_name, doc_id, doc_name = str(ctx.get("userName") or "anh/chị"), str(ctx.get("documentId") or ctx.get("document_id") or ""), str(ctx.get("documentName") or ctx.get("document_name") or "")
    quota_line, recovery_line = "", ""
    is_recovery = "[QUANTA_INCIDENT_RECOVERY]" in (message or "")
    if is_recovery or any(d in ("billing_support", "review_bank_export") for d in domains):
        snap_ro = await _orch_hook("build_unified_state_snapshot", build_unified_state_snapshot)(ctx, str(ctx.get("userId") or ""), str(ctx.get("userEmail") or ""), include_social=False)
        q_sum = snap_ro.get("quotaSummary") or {}
        if q_sum:
            quota_line = f"Hạn mức tài khoản thực tế: Gói `{q_sum.get('planCode', 'FREE')}`, còn `{q_sum.get('remainingTokens')}` / `{q_sum.get('limitTokens')}` token (exhausted={bool(q_sum.get('exhausted'))}).\n"
        if is_recovery:
            recovery_line = (
                f"HIỆN TRẠNG DỮ LIỆU THẬT KHI SỰ CỐ NỔ RA: giáo trình={int((snap_ro.get('documentsSummary') or {}).get('count') or 0)}, "
                f"câu hỏi Bước 3={int(snap_ro.get('step3QuestionsCount') or 0)}, câu hỏi Bước 4={int(snap_ro.get('step4QuestionsCount') or 0)}, đề thi đã lưu={int((snap_ro.get('examsSummary') or {}).get('count') or 0)}.\n"
                "QUY TẮC CHẨN ĐOÁN SỰ CỐ: Đọc kỹ `Lý do lỗi` / `Thông báo lỗi hiển thị trên DOM`; gọi tool kiểm tra đúng thực thể của bước lỗi (`exam.list` nếu liên quan đề thi/xuất đề, `doc.list` nếu tài liệu, `billing.read` nếu thanh toán). "
                "TUYỆT ĐỐI KHÔNG tự quy kết nút giao diện bị khóa (`disabled`) là do gói FREE khi dữ liệu nguồn đang trống (0 câu hỏi/0 đề) hoặc DOM đã ghi rõ lý do khác. "
                "TUYỆT ĐỐI KHÔNG đổ lỗi cho hạn mức Token khi `exhausted=False` / `remainingTokens > 0` hoặc lỗi HTTP `500` ở các API không tiêu thụ AI token (như `/exams/export`, `/documents/`, `/qgroups/`); phải báo thẳng là lỗi xử lý ở dịch vụ tương ứng và hướng dẫn thử lại hoặc gửi phiếu hỗ trợ.\n"
            )
    ui_facts = _build_closed_world_ui_facts(message, screen, user_role=str(ctx.get("userRole") or ctx.get("role") or ""))
    time_line = format_vietnam_time_context().get("promptLine", "")
    obs_line = f"DỮ LIỆU ĐÃ ĐỌC TRƯỚC ĐÓ:\n{initial_observations}\n" if initial_observations else ""
    return (
        f"Bạn là Quanta v3.2 — Trợ lý Khảo thí & Học thuật của QuizGen AI.\n"
        f"Người dùng: {user_name} | Màn hình: {screen_label} ({screen}).\n"
        + (f"{time_line}\n" if time_line else "")
        + (f"Giáo trình đang chọn: {doc_name} (ID: {doc_id}).\n" if (doc_id or doc_name) else "")
        + quota_line + recovery_line + ui_facts + obs_line
        + "NGUYÊN TẮC:\n"
        "1. Đây là luồng tra cứu & giải đáp học thuật (chỉ đọc). Dùng Read Tools (`doc.list`, `doc.readPages`, `doc.searchRag`, `exam.list`, `qgroup.findContacts`, `forum.listPosts`, `studyGroup.list`, `billing.read`, `web.search`) để lấy dữ liệu thật trước khi trả lời; TUYỆT ĐỐI KHÔNG đọc email/dữ liệu mẫu từ nhãn giao diện!\n"
        "2. TUYỆT ĐỐI KHÔNG gọi lặp lại cùng một tool với cùng tham số khi đã có kết quả; nếu `doc.list` lọc từ khóa trả về `[]` và kho vẫn còn tài liệu, chỉ thử tối đa 1 lần `doc.list(keyword='')` hoặc chuyển thẳng sang `web.search` / trả lời.\n"
        "3. TUYỆT ĐỐI KHÔNG tuyên bố 'em đã đăng / đã gửi / đã xóa / đã tạo / đã lưu / đã cập nhật / đã mở đường link / đã chuyển màn hình' ở luồng này; nếu người dùng nhờ viết/gợi ý nội dung, chỉ trình bày bản nháp rồi hỏi Thầy/Cô có muốn đăng/áp dụng không.\n"
        "4. Không tự bịa ID, số liệu hay đường dẫn URL (`https://...`); chỉ được dẫn URL thật nằm trong kết quả tool hoặc SỰ THẬT GIAO DIỆN ĐÓNG bên trên. Công thức viết bằng LaTeX `$...$` / `$$...$$`.\n"
        "5. Không nhắc tên biến/ID kỹ thuật hoặc mã bản ghi thô (như `data-testid`, `profile.modal`, `tb-055`, `post-...`, `sgrp-...`, `qg-...`, `avatar_url`, `$IMAGE_0$`) trong câu trả lời cho người dùng.\n"
        '6. Cuối câu trả lời kèm 2 gợi ý ngắn: `[[FOLLOWUPS: "Gợi ý 1" | "Gợi ý 2"]]`.\n'
        "7. LUÔN bám sát ĐÚNG tên giáo trình, chủ đề và thực thể trong câu hỏi HIỆN TẠI của Thầy/Cô; KHÔNG lấy nhầm giáo trình ở lượt hội thoại trước nếu lượt này nêu tên sách/chủ đề khác."
        + __import__(f"{__package__}.piggyback_judge" if __package__ else "src.quanta_v3.piggyback_judge", fromlist=["build_prev_eval_prompt_suffix"]).build_prev_eval_prompt_suffix(ctx.get("_safeHistory"))
    )


async def _run_readonly_react_path(
    generator: Any, message: str, safe_history: Optional[List[Dict[str, Any]]], ctx: Dict[str, Any],
    attachments: Any, route_info: Dict[str, Any], token_tally: Dict[str, int],
    initial_observations: Optional[str] = None, turn_deadline: Optional[float] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Path 2: Vòng lặp ReAct chỉ dùng Read Tools (tối đa 6 bước) cho tra cứu RAG & hỏi đáp học thuật."""
    domains = route_info.get("domains") or list(DOMAINS)
    tools = _orch_hook("get_v3_tool_declarations", get_v3_tool_declarations)(domains=None if route_info.get("route_mode") == "fallback_all" else domains, read_only=True, include_readonly_actions=True, predicted_tools=route_info.get("predicted_tools"))
    tool_count = len(tools.function_declarations) if tools is not None else 0
    system_instruction = await _build_react_sys_instruction(message, ctx, domains, initial_observations=initial_observations)

    contents: List[Any] = generator._build_gemini_contents(message, safe_history, attachments)
    rag_sources, seen_rag, seen_calls, tool_trace, tool_errors = [], set(), {}, [], []
    final_reply, is_sim_llm = "", _is_sim_llm_ctx(ctx)
    exec_fn = _orch_hook("execute_v3_tool", execute_v3_tool)
    bridge = _orch_hook("get_openapi_bridge", get_openapi_bridge)()

    for _step in range(MAX_REACT_STEPS):
        resp = None
        sim_fn = (lambda c=list(contents): simulate_react_readonly_step(message, c, system_instruction)) if is_sim_llm else None
        async for ev in _call_llm_streamed(generator, system_instruction, contents, tools=tools, token_tally=token_tally, sim_response_fn=sim_fn, turn_deadline=turn_deadline):
            if ev.get("type") == "ping":
                yield ev
            elif ev.get("type") == "_llm_result":
                resp = ev["response"]

        fn_calls = _extract_function_calls(resp)
        if not fn_calls:
            final_reply = _extract_text(resp)
            if final_reply and re.search(
                r"(?:^|[.!?\n]\s*)(?:em\s+|quanta\s+|hệ\s*thống\s+)?đã\s+(?:soạn\s+và\s+)?(?:đăng|gửi|xóa|xoá|lưu|cập\s*nhật|thu\s*hồi|tạo)\s+(?:bài(?:\s*viết)?|bình\s*luận|tin\s*nhắn|phiếu|ticket|nhóm|hồ\s*sơ|đơn(?:\s*hàng)?|đề(?:\s*thi)?|tùy\s*chọn)",
                final_reply, re.IGNORECASE,
            ):
                final_reply = final_reply.rstrip() + "\n\n> ⚠️ **Lưu ý:** Ở luồng tra cứu này em mới dừng ở bước gợi ý/soạn nội dung chứ chưa thực thi thay đổi lên hệ thống. Thầy/Cô có muốn em thực hiện ngay không ạ?"
            break

        contents.append(resp.candidates[0].content)
        fn_parts = []
        for fc in fn_calls:
            t_name = str(fc.name)
            t_args = _proto_to_python(getattr(fc, "args", None)) if getattr(fc, "args", None) else {}
            t_args = t_args if isinstance(t_args, dict) else {}
            try:
                call_key = (t_name, json.dumps(t_args, sort_keys=True, ensure_ascii=False))
            except Exception:
                call_key = (t_name, str(t_args))

            if call_key in seen_calls:
                dup = {"result": seen_calls[call_key], "duplicateBlocked": True, "note": "DUPLICATE_CALL_BLOCKED: Công cụ và tham số y hệt đã được gọi ở bước trước trong lượt này. KHÔNG gọi lặp lại; hãy dùng công cụ khác (vd bỏ bớt từ khóa `keyword=''`, hoặc `web.search`) hay trả lời ngay."}
                fn_parts.append(types.Part(function_response=types.FunctionResponse(name=t_name, response=_sanitize_for_proto(dup))))
                continue

            yield {"type": "status", "status": "tool_call", "tool": t_name, "message": V3_TOOL_STATUS_LABELS.get(t_name, f"Đang thực thi {t_name}...")}
            t0 = time.perf_counter()
            if not is_readonly_step(t_name, t_args, bridge):
                ro_sub = str((t_args.get("action") or t_args.get("mode") or "")).strip().lower()
                out = {"ok": False, "id": "", "items": [], "url": "", "error": f"READONLY_PATH_BLOCKED:{t_name}:{ro_sub}"}
            else:
                out = await exec_fn(t_name, t_args, ctx, message, generator=generator)
            seen_calls[call_key] = out
            err = str(out.get("error") or "")
            tool_trace.append({"name": t_name, "ok": bool(out.get("ok")), "errorCode": err[:80], "latencyMs": int(round((time.perf_counter() - t0) * 1000)), "argsSig": call_key[1][:120]})
            if err:
                tool_errors.append(f"{t_name}:{err[:80]}")
            for src in out.get("rag_sources") or []:
                key = (src.get("documentName"), src.get("pageNumber"))
                if key not in seen_rag:
                    seen_rag.add(key)
                    rag_sources.append(src)
            fn_parts.append(types.Part(function_response=types.FunctionResponse(name=t_name, response=_sanitize_for_proto({"result": out}))))
        contents.append(types.Content(role="user", parts=fn_parts))

    if not final_reply:
        synth = None
        sim_synth_fn = (lambda c=list(contents): simulate_react_readonly_step(message, c, system_instruction)) if is_sim_llm else None
        async for ev in _call_llm_streamed(generator, system_instruction, contents, tools=None, token_tally=token_tally, sim_response_fn=sim_synth_fn, turn_deadline=turn_deadline):
            if ev.get("type") == "ping":
                yield ev
            elif ev.get("type") == "_llm_result":
                synth = ev["response"]
        final_reply = _extract_text(synth) or "Dạ em đã tra cứu thông tin, Thầy/Cô vui lòng đặt câu hỏi cụ thể hơn nếu cần bổ sung ạ."

    yield {"type": "_react_done", "reply": final_reply, "ragSources": rag_sources, "toolTrace": tool_trace, "toolErrors": tool_errors, "toolCount": tool_count, "seenCalls": list(seen_calls.items())}


async def _run_read_then_plan_rounds(
    plan_obj: Dict[str, Any], executor: Any, snapshot: Dict[str, Any], ctx: Dict[str, Any],
    message: str, generator: Any, status_callback: Any, planner_sys: str,
    planner_contents: List[Any], token_tally: Dict[str, int], sim_plan_fn: Any,
    executed_plan: List[Dict[str, Any]], turn_deadline: Optional[float] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Vòng đọc đa nhịp `read_then_plan` dừng theo điều kiện thực tế (không hardcode 3 vòng)."""
    max_rounds = _read_num_env("QUANTA_MAX_READ_PLAN_ROUNDS", 6, int)
    time_budget = _read_num_env("QUANTA_READ_PLAN_TIME_BUDGET_SEC", 25.0, float)
    t_start = time.perf_counter()
    bridge = _orch_hook("get_openapi_bridge", get_openapi_bridge)()

    current_plan, read_res = plan_obj, None
    accum_outputs, accum_actions, accum_cmds, accum_executed, accum_rag = {}, [], [], [], []
    seen_calls: Set[Tuple[str, str]] = set()
    seen_evidence: Set[str] = set()
    no_progress, round_num, guard_retry = 0, 0, 0

    while isinstance(current_plan, dict) and current_plan.get("mode") == "read_then_plan" and round_num < max_rounds:
        if round_num > 0 and ((time.perf_counter() - t_start) >= time_budget or (turn_deadline is not None and time.monotonic() >= turn_deadline)):
            break
        raw_steps = current_plan.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps:
            break
        blocked = [str(s.get("tool") or "").strip() for s in raw_steps if isinstance(s, dict) and not is_readonly_step(str(s.get("tool") or "").strip(), s.get("args") if isinstance(s.get("args"), dict) else {}, bridge)]
        if blocked:
            if guard_retry == 0:
                guard_retry += 1
                obs_hint = _compact_read_observations(accum_outputs, max_chars=1800) if accum_outputs else "{}"
                corr_msg = f"LỖI CẤU TRÚC: Công cụ ghi ({', '.join(blocked)}) KHÔNG được phép chạy trong `read_then_plan` (dữ liệu đã đọc: {obs_hint}). Hãy xuất lại DUY NHẤT 1 JSON `mode:\"plan\"` (nếu đã đủ ID/tham số) hoặc chỉ đưa các Read Tool thuần vào `read_then_plan`."
                corr_resp = None
                async for ev in _call_llm_streamed(generator, planner_sys, list(planner_contents) + [types.Content(role="user", parts=[types.Part(text=corr_msg)])], tools=None, token_tally=token_tally, sim_response_fn=sim_plan_fn, fast_json=True, response_mime_type="application/json", turn_deadline=turn_deadline, model_role="planner"):
                    if ev.get("type") == "ping":
                        yield ev
                    elif ev.get("type") == "_llm_result":
                        corr_resp = ev["response"]
                next_p = _parse_json_object(_extract_text(corr_resp))
                if isinstance(next_p, dict) and next_p.get("mode") in ("plan", "read_then_plan", "clarify", "react_readonly"):
                    current_plan = next_p
                    if current_plan.get("mode") != "read_then_plan":
                        break
                    continue
            read_res = ExecutionResult(ok=False, status="failed", errorCode="READ_ONLY_GUARD_BLOCKED", errorMessage=f"Công cụ '{blocked[0]}' không được phép chạy trong pha đọc read_then_plan.", stepsExecuted=accum_executed, stepOutputs=accum_outputs, actions=accum_actions, v3Commands=accum_cmds, ragSources=accum_rag)
            yield {"type": "_read_plan_done", "plan": current_plan, "readRes": read_res}
            return

        round_num += 1
        prefixed_steps = _prefix_round_steps(raw_steps, round_num)
        if not prefixed_steps:
            break

        round_sigs: List[Tuple[str, str]] = [canonical_call_sig(str(st.get("tool") or ""), st.get("args") if isinstance(st.get("args"), dict) else {}) for st in prefixed_steps]

        if all(sig in seen_calls for sig in round_sigs):
            break
        seen_calls.update(round_sigs)
        executed_plan.extend(prefixed_steps)
        read_res = await executor.execute_plan(steps=prefixed_steps, snapshot=snapshot, context=ctx, user_message=message, generator=generator, initial_step_outputs=accum_outputs, initial_actions=accum_actions, initial_commands=accum_cmds, initial_executed=accum_executed, initial_rag_sources=accum_rag, status_callback=status_callback, allow_disambiguation=False)
        accum_outputs, accum_actions = dict(read_res.stepOutputs), list(read_res.actions)
        accum_cmds, accum_executed, accum_rag = list(read_res.v3Commands), list(read_res.stepsExecuted), list(read_res.ragSources)
        if not read_res.ok or read_res.status != "completed":
            break

        round_ev = set()
        for st in prefixed_steps:
            round_ev.update(_extract_evidence_keys(accum_outputs.get(st["id"])))
        if not (round_ev - seen_evidence):
            no_progress += 1
        else:
            seen_evidence.update(round_ev)
            no_progress = 0
        if no_progress >= 2 or round_num >= max_rounds or (time.perf_counter() - t_start) >= time_budget or (turn_deadline is not None and time.monotonic() >= turn_deadline):
            break

        obs_txt = _compact_read_observations(accum_outputs, max_chars=3500)
        avail_vars = ", ".join(f"${k}" for k in accum_outputs.keys())
        replan_contents = list(planner_contents) + [types.Content(role="user", parts=[types.Part(text=f"KẾT QUẢ ĐỌC DỮ LIỆU THẬT (Vòng {round_num}, biến có sẵn: {avail_vars}):\n{obs_txt}\nHãy xuất JSON `mode: \"plan\"` (hoặc `read_then_plan` nếu cần đọc thêm, `clarify`, `react_readonly`).")])]
        replan_resp = None
        async for ev in _call_llm_streamed(generator, planner_sys, replan_contents, tools=None, token_tally=token_tally, sim_response_fn=sim_plan_fn, fast_json=True, response_mime_type="application/json", turn_deadline=turn_deadline, model_role="planner"):
            if ev.get("type") == "ping":
                yield ev
            elif ev.get("type") == "_llm_result":
                replan_resp = ev["response"]
        next_plan = _parse_json_object(_extract_text(replan_resp))
        if not isinstance(next_plan, dict) or next_plan.get("mode") not in ("plan", "read_then_plan", "clarify", "react_readonly"):
            break
        if next_plan.get("mode") == "plan" and isinstance(next_plan.get("steps"), list):
            if (cp := guard_ambiguous_round2_write(next_plan["steps"], accum_outputs, message)) is not None:
                current_plan = cp
                break
        current_plan = next_plan
        if current_plan.get("mode") != "read_then_plan":
            break
    yield {"type": "_read_plan_done", "plan": current_plan, "readRes": read_res}
