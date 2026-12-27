# -*- coding: utf-8 -*-
"""Clarify-intent session packing, restoration, and option formatting."""
from __future__ import annotations
import asyncio, json, time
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
