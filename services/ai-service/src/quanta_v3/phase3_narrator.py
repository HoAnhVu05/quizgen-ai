# -*- coding: utf-8 -*-
"""
Quanta v3.2 — Phase 3 Grounded Narrator & Reply Sanitizers (`phase3_narrator.py`):
- Kiểm tra điều kiện dùng Fast Template 0ms cho các lệnh ghi/UI rõ ràng (`_can_use_fast_phase3_template`).
- Sinh phản hồi tiếng Việt bám sát `ExecutionResult` qua template hoặc LLM Phase 3 (`_render_phase3_reply`).
- Tách `[[FOLLOWUPS: ...]]`, lọc rò rỉ UI map (`sanitize_ui_leaks`) và kiểm duyệt trung thực (`verify_and_sanitize_reply`).
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from google.genai import types

try:
    from ..vn_lunar_calendar import format_vietnam_time_context
except (ImportError, ValueError):
    from src.vn_lunar_calendar import format_vietnam_time_context  # type: ignore

try:
    from .error_catalog import INTERNAL_ERR_CODE_VI_MAP, sanitize_user_facing_error as _sanitize_err_impl
    from .llm_runtime import _accepts_kwarg, _extract_text, _generate_step_with_fallback, verify_and_sanitize_reply
    from .llm_sim import simulate_phase3_reply
    from .narrator_templates import build_fast_phase3_reply as _build_fast_reply_impl
    from .openapi_bridge import get_openapi_bridge
    from .piggyback_judge import build_prev_eval_prompt_suffix, extract_and_strip_prev_eval
    from .plan_executor import ExecutionResult
    from .ui_whitelist import sanitize_ui_leaks
except ImportError:
    from src.quanta_v3.error_catalog import INTERNAL_ERR_CODE_VI_MAP, sanitize_user_facing_error as _sanitize_err_impl
    from src.quanta_v3.llm_runtime import _accepts_kwarg, _extract_text, _generate_step_with_fallback, verify_and_sanitize_reply
    from src.quanta_v3.piggyback_judge import build_prev_eval_prompt_suffix, extract_and_strip_prev_eval
    from src.quanta_v3.llm_sim import simulate_phase3_reply
    from src.quanta_v3.narrator_templates import build_fast_phase3_reply as _build_fast_reply_impl
    from src.quanta_v3.openapi_bridge import get_openapi_bridge
    from src.quanta_v3.plan_executor import ExecutionResult
    from src.quanta_v3.ui_whitelist import sanitize_ui_leaks

_INTERNAL_ERR_CODE_VI_MAP = INTERNAL_ERR_CODE_VI_MAP

_ORCH_MOD = f"{__package__}.orchestrator" if __package__ else "src.quanta_v3.orchestrator"
_SYNTHESIS_READ_TOOLS = {"doc.searchRag", "doc.readPages", "web.search"}
_LOOKUP_READ_TOOLS = {"doc.list", "exam.list", "exam.inspect", "forum.listPosts", "qgroup.findContacts", "studyGroup.list", "billing.read"}
_NARRATOR_SKIP_KEYS = {"embedding", "vector", "raw_chunks", "password", "password_hash", "visualSteps"}


def _orch_hook(attr: str, default: Any) -> Any:
    """Tra cứu hàm trong namespace `orchestrator` để giữ tương thích `mock.patch('src.quanta_v3.orchestrator.*')`."""
    mod = sys.modules.get(_ORCH_MOD) or sys.modules.get("src.quanta_v3.orchestrator")
    return getattr(mod, attr, default) if mod is not None else default


def _finalize_reply(
    raw_reply: str, actions: List[Dict[str, Any]], user_message: str, suggestions: List[str],
    executed_tools_ok: Optional[int] = None,
    token_tally: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[str], List[str], List[str]]:
    """Tách FOLLOWUPS + PREV_EVAL ẩn, lọc rò rỉ UI map qua `sanitize_ui_leaks`, và kiểm duyệt trung thực."""
    reply_out, prev_eval = extract_and_strip_prev_eval((raw_reply or "").strip())
    if token_tally is not None and prev_eval is not None:
        token_tally["prevEval"] = prev_eval
    out_suggestions, verifier_flags = list(suggestions), []
    followup_match = re.search(r"\[\[\s*FOLLOWUPS\s*:\s*(.+?)\s*\]\]", reply_out, re.IGNORECASE | re.DOTALL)
    if followup_match:
        raw_items = followup_match.group(1).strip()
        parsed: List[str] = []
        if raw_items.startswith("["):
            try:
                arr = json.loads(raw_items)
                if isinstance(arr, list):
                    parsed = [str(x).strip().strip("\"'") for x in arr if str(x).strip()]
            except Exception:
                parsed = []
        if not parsed:
            parsed = [p.strip().strip("\"' ") for p in re.split(r"\s*\|\s*", raw_items) if p.strip().strip("\"' ")]
        if parsed:
            out_suggestions = parsed[:3]
        reply_out = re.sub(r"\s*\[\[\s*FOLLOWUPS\s*:.*?\]\]\s*", "", reply_out, flags=re.IGNORECASE | re.DOTALL).strip()

    reply_out, leaked_tokens = sanitize_ui_leaks(reply_out)
    if leaked_tokens:
        verifier_flags.append("ui_whitelist_sanitized")
    before_verify = reply_out
    reply_out = verify_and_sanitize_reply(
        reply_out,
        actions,
        user_message,
        executed_tools_ok=executed_tools_ok,
        verifier_flags=verifier_flags,
    )
    if (reply_out != before_verify or "forged_ui_badge_stripped" in verifier_flags) and "verifier_sanitized" not in verifier_flags:
        verifier_flags.append("verifier_sanitized")
    return reply_out, out_suggestions, verifier_flags, leaked_tokens


def _build_disambiguation_reply(exec_res: ExecutionResult) -> str:
    choices = (exec_res.pausedSession or {}).get("choices") or []
    lines = ["Dạ hệ thống tìm thấy nhiều kết quả khớp với yêu cầu của Thầy/Cô. Vui lòng chọn 1 mục bên dưới (nhắn số thứ tự hoặc bấm chọn) để em tiếp tục ạ:"]
    for ch in choices:
        sub = f" — {ch['subtitle']}" if ch.get("subtitle") else ""
        lines.append(f"{ch.get('index')}. **{ch.get('label')}**{sub}")
    return "\n".join(lines)


def _build_confirmation_reply(exec_res: ExecutionResult) -> str:
    paused = exec_res.pausedSession or {}
    title = str(paused.get("title") or "Xác nhận thao tác quan trọng").strip()
    summary = str(paused.get("summary") or "Thao tác này có thể làm thay đổi dữ liệu hoặc khởi tạo giao dịch thanh toán.").strip()
    return (
        f"⚠️ **{title}**\n{summary}\n\n"
        "Thầy/Cô vui lòng bấm **Xác nhận thực hiện** (hoặc nhắn **\"Xác nhận\"**) để em tiến hành, hoặc bấm **Hủy bỏ** nếu muốn dừng lại ạ."
    )


def _sanitize_user_facing_error(err_text: str) -> str:
    """Làm sạch lỗi kỹ thuật trước khi hiển thị cho người dùng (ủy quyền sang `error_catalog.py`)."""
    return _sanitize_err_impl(err_text)


def _build_fallback_execution_summary(exec_res: ExecutionResult) -> str:
    if exec_res.status == "paused_disambiguation":
        return _build_disambiguation_reply(exec_res)
    if exec_res.status == "paused_confirm":
        return _build_confirmation_reply(exec_res)
    if not exec_res.ok:
        return f"Dạ em chưa thể hoàn tất thao tác: {_sanitize_user_facing_error(exec_res.errorMessage or exec_res.errorCode)}"
    if exec_res.actions:
        clean_s = [s for s in (str((a.get("data") or {}).get("intentSummary") or a.get("type") or "") for a in exec_res.actions if isinstance(a, dict)) if s]
        if clean_s:
            return "Dạ em đã chuẩn bị và kích hoạt thao tác theo yêu cầu: " + "; ".join(clean_s[:4]) + "."
    return "Dạ em đã xử lý xong yêu cầu của Thầy/Cô ạ."


def _is_step_read_only(step: Dict[str, Any], step_outputs: Dict[str, Any]) -> bool:
    t, sid = str(step.get("tool") or "").strip(), str(step.get("id") or "").strip()
    if t in _LOOKUP_READ_TOOLS or t in _SYNTHESIS_READ_TOOLS:
        return True
    if t in ("payment.manage", "account.manage", "support.prepareTicket") and sid in step_outputs:
        out_obj = step_outputs.get(sid)
        if isinstance(out_obj, dict) and not out_obj.get("action") and not out_obj.get("v3_command"):
            return True
    return False


def _can_use_fast_phase3_template(exec_res: ExecutionResult) -> bool:
    """True khi mọi bước thành công thực sự phát hành động ghi/UI/v3_command, tuyệt đối không skip Phase 3 LLM khi chỉ đọc dữ liệu."""
    if not exec_res.ok or exec_res.status != "completed" or (not exec_res.actions and not exec_res.v3Commands):
        return False
    steps = exec_res.stepsExecuted or []
    if not steps:
        return False
    step_outputs = exec_res.stepOutputs if isinstance(exec_res.stepOutputs, dict) else {}
    bridge = _orch_hook("get_openapi_bridge", get_openapi_bridge)()
    for idx, s in enumerate(steps):
        tool = str(s.get("tool") or "").strip()
        if tool in _SYNTHESIS_READ_TOOLS:
            return False
        if tool.startswith("api."):
            spec = bridge.get_tool_spec(tool)
            if spec is None or spec.method == "GET":
                return False
        if _is_step_read_only(s, step_outputs) and not any(not _is_step_read_only(later, step_outputs) for later in steps[idx + 1 :]):
            return False
    return True


def _build_fast_phase3_reply(exec_res: ExecutionResult) -> str:
    """Sinh câu trả lời tiếng Việt trực tiếp từ dữ liệu `ExecutionResult` đã xác thực (0ms, 0 LLM call)."""
    return _build_fast_reply_impl(exec_res, _build_fallback_execution_summary)


def _compact_step_item(item: Any) -> Any:
    """Chiếu gọn bản ghi kết quả tool cho Phase 3 Narrator (giữ đủ mọi trường đọc, giới hạn độ dài)."""
    if not isinstance(item, dict):
        return item if isinstance(item, (int, float, bool)) else str(item)[:500]
    out_d: Dict[str, Any] = {}
    for k, v in item.items():
        if k in _NARRATOR_SKIP_KEYS or v in (None, "", [], {}):
            continue
        if isinstance(v, str):
            out_d[k] = v[:900]
        elif isinstance(v, (int, float, bool)):
            out_d[k] = v
        elif isinstance(v, list):
            out_d[k] = [_compact_step_item(sub) for sub in v[:6]]
        elif isinstance(v, dict):
            sub_d = {sk: (sv[:300] if isinstance(sv, str) else sv) for sk, sv in list(v.items())[:8] if sk not in _NARRATOR_SKIP_KEYS and sv not in (None, "")}
            if sub_d:
                out_d[k] = sub_d
    return out_d


async def _render_phase3_reply(
    generator: Any, user_message: str, exec_res: ExecutionResult, token_tally: Dict[str, int], sim_llm: bool = False, turn_deadline: Optional[float] = None,
) -> str:
    """Phase 3: Trình bày câu trả lời tự nhiên bám sát 100% kết quả tất định từ PlanExecutor."""
    if sim_llm:
        token_tally["completion"] = int(token_tally.get("completion") or 0) + 45
        return simulate_phase3_reply(exec_res)
    if exec_res.status == "paused_confirm":
        return _build_confirmation_reply(exec_res)
    if exec_res.status == "paused_disambiguation":
        return _build_disambiguation_reply(exec_res)
    if _can_use_fast_phase3_template(exec_res):
        return _build_fast_phase3_reply(exec_res)

    _skip_extra = {"ok", "id", "items", "url", "error", "action", "actions", "rag_sources", "v3_command"} | _NARRATOR_SKIP_KEYS
    compact_steps = []
    for s in exec_res.stepsExecuted:
        out = exec_res.stepOutputs.get(str(s.get("id") or "")) or {}
        items = out.get("items") if isinstance(out.get("items"), list) else []
        raw_extra = {k: v for k, v in out.items() if k not in _skip_extra and v not in (None, "", [], {})} if isinstance(out, dict) else {}
        extra_data = _compact_step_item(raw_extra) if raw_extra else {}
        entry = {
            "stepId": str(s.get("id") or ""), "tool": s.get("tool"), "ok": s.get("ok"),
            "resolvedId": out.get("id") or "", "url": out.get("url") or "",
            "itemCount": len(items), "topItems": [_compact_step_item(it) for it in items[:5]],
        }
        if isinstance(extra_data, dict) and extra_data:
            entry["data"] = {k: extra_data[k] for k in list(extra_data.keys())[:8]}
        compact_steps.append(entry)
    compact_actions = [
        {k: (a.get("data") or {}).get(k) if k != "type" else a.get("type") for k in ("type", "actionType", "targetScreen", "targetName", "intentSummary", "downloadUrl", "autoSubmit")}
        for a in exec_res.actions if isinstance(a, dict)
    ]

    time_ctx = format_vietnam_time_context()
    narrator_sys = (
        "Bạn là Phase 3 Narrator của Quanta v3.2. Hãy trả lời ngắn gọn, lịch sự bằng tiếng Việt ('em' / 'Thầy/Cô'), "
        f"BÁM SÁT TUYỆT ĐỐI vào `ExecutionResult` dưới đây:\n- Thời gian hiện tại (GMT+7): {time_ctx.get('promptLine', '')}.\n"
        "- KHÔNG bịa thêm ID, link tải, số lượng hay kết quả ngoài JSON.\n"
        "- Khi có kết quả tra cứu nội dung giáo trình (`doc.searchRag`, `doc.readPages`) chứa `excerpt` / `text`, "
        "BẮT BUỘC trả lời trực tiếp câu hỏi của Thầy/Cô bằng cách tóm tắt/trích dẫn nội dung thực tế từ `excerpt` "
        "kèm tên tài liệu (`documentName`), chương (`chapter`), trang (`pageNumber`). TUYỆT ĐỐI KHÔNG chỉ nói chung chung kiểu 'đã tìm thấy, Thầy/Cô xem bên dưới nhé'!\n"
        "- Nếu `actions` rỗng (`[]`), TUYỆT ĐỐI KHÔNG được nói 'đã mở đường link', 'đã chuyển màn hình', hay 'đã bấm nút/thực hiện thao tác giao diện'.\n"
        "- Nếu `autoSubmit=false` ở phiếu hỗ trợ, nhắc người dùng kiểm tra và bấm Gửi Ticket.\n"
        "- KHÔNG nhắc tên biến, tên tool, `data-testid`, mã zone hay mã bản ghi kỹ thuật thô (`tb-...`, `post-...`, `sgrp-...`, `qg-...`, `avatar_url`, `$IMAGE_0$`).\n"
        '- Cuối câu kèm: `[[FOLLOWUPS: "Gợi ý 1" | "Gợi ý 2"]]`.'
        + build_prev_eval_prompt_suffix(token_tally.get("_safeHistory") if isinstance(token_tally, dict) else None)
    )
    payload_txt = json.dumps({
        "userMessage": user_message, "currentTimeVN": time_ctx, "ok": exec_res.ok, "status": exec_res.status,
        "flowId": exec_res.flowId, "errorCode": exec_res.errorCode, "errorMessage": exec_res.errorMessage,
        "steps": compact_steps, "actions": compact_actions, "v3Commands": exec_res.v3Commands,
    }, ensure_ascii=False)
    contents = [types.Content(role="user", parts=[types.Part(text=payload_txt)])]
    gen_fn = _orch_hook("_generate_step_with_fallback", _generate_step_with_fallback)
    extra_kw = {}
    if turn_deadline is not None and _accepts_kwarg(gen_fn, "turn_deadline"):
        extra_kw["turn_deadline"] = max(float(turn_deadline), time.monotonic() + 8.0)
    if _accepts_kwarg(gen_fn, "model_role"):
        extra_kw["model_role"] = "narrator"
    try:
        resp = await asyncio.to_thread(gen_fn, generator, narrator_sys, contents, None, None, token_tally, **extra_kw)
        txt = _extract_text(resp)
        if txt:
            return txt
    except Exception:
        pass
    return _build_fallback_execution_summary(exec_res)
