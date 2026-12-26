# -*- coding: utf-8 -*-
"""Quanta Copilot /chat and /chat/stream endpoints."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..ai_helpers import _is_sim_llm_request, _read_system_operational_config, _spawn_background_task
from ..auth import get_optional_user_id
from ..chat_helpers import (
    _attach_quota_summary,
    _attach_recent_chat_attachments_async,
    _compact_attachments,
    _get_user_memory_dict,
    _learn_from_interaction,
    _load_recent_chat_attachments_in_thread,
    _populate_verified_identity,
    _resolve_chat_user_id,
    _sanitize_untrusted_context,
    _save_chat_turn,
)
from ..copilot_media import persist_chat_attachments
from ..copilot_memory import load_authoritative_recent_history, update_rolling_conversation_summary
from ..database import SessionLocal, get_db
from ..quanta_observatory import record_observatory_turn
from ..quanta_v3.llm_runtime import verify_and_sanitize_reply
from ..token_quota import enforce_token_quota, estimate_tokens_from_text, record_ai_token_usage

logger = logging.getLogger("ai-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post("/chat")
@router.post("/ai/chat")
async def chat_copilot_endpoint(
    req: Dict[str, Any],
    request: Request,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """API QuizGen Copilot: Trợ lý hội thoại học thuật Quanta v3.0 (Multi-turn, Multimodal, Dynamic Memory, Structured Actions)"""
    sys_cfg = await asyncio.to_thread(_read_system_operational_config)
    flags = sys_cfg.get("feature_flags") or {}
    if flags.get("ai_copilot_enabled") is False:
        raise HTTPException(
            status_code=403,
            detail="Phân hệ Quanta AI Copilot hiện đang tạm đóng bởi Quản trị viên."
        )
    message = str(req.get("message") or "").strip()
    attachments = req.get("attachments") or []
    if not message and not attachments:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn hoặc tệp đính kèm không được để trống.")

    history = req.get("history") or []
    raw_ctx = req.get("context")
    context = _sanitize_untrusted_context(raw_ctx)
    is_sim_llm = _main()._is_sim_llm_request(request)
    if is_sim_llm:
        context["_sim_llm"] = True
        if isinstance(raw_ctx, dict) and isinstance(raw_ctx.get("_simPlan"), dict):
            context["_simPlan"] = raw_ctx["_simPlan"]
    else:
        context.pop("_simPlan", None)

    effective_user_id = _resolve_chat_user_id(user_id, x_user_email, context, x_user_id)
    if not is_sim_llm:
        _attach_quota_summary(context, _main().enforce_token_quota(effective_user_id, x_user_email or context.get("userEmail")))
    context["userId"] = effective_user_id
    auth_hdr = (request.headers.get("authorization") or "").strip()
    if auth_hdr:
        context["authorization"] = auth_hdr
    _main()._populate_verified_identity(effective_user_id, context)
    history = _main().load_authoritative_recent_history(db, effective_user_id, history, limit=12)

    academic_memory = _main()._get_user_memory_dict(db, effective_user_id)
    persisted_att: Optional[List[Dict[str, Any]]] = None
    if attachments:
        persisted_att = await asyncio.to_thread(persist_chat_attachments, attachments)
        if persisted_att:
            context["_chatAttachments"] = persisted_att
    else:
        await _attach_recent_chat_attachments_async(context, effective_user_id, history)
    try:
        result = await _main().generator.chat_with_copilot(
            message=message,
            history=history,
            context=context,
            attachments=attachments,
            academic_memory=academic_memory,
        )
    finally:
        context.pop("authorization", None)
        context.pop("_authHeader", None)

    reply_text = result.get("reply", "")
    actions = result.get("actions", [])
    suggestions = result.get("suggestedActions", [])
    rag_sources = result.get("ragSources", [])
    usage = result.get("usage") or {}

    assigned_trace_id = f"tr-{uuid4().hex[:14]}"
    _main()._save_chat_turn(db, effective_user_id, message, persisted_att or attachments, reply_text, actions, suggestions, rag_sources, context, trace_id=assigned_trace_id)
    _main()._learn_from_interaction(db, effective_user_id, message, context, actions)
    _main()._spawn_background_task(_main().update_rolling_conversation_summary(effective_user_id, _main().generator, skip_llm=is_sim_llm))
    trace_id = _main().record_observatory_turn(
        db,
        user_id=effective_user_id,
        user_email=str(x_user_email or context.get("userEmail") or ""),
        message=message,
        context=context,
        final_event=result,
        trace_id=assigned_trace_id,
    )
    if not is_sim_llm:
        _main().record_ai_token_usage(
            db=db,
            user_id=effective_user_id,
            operation="copilot_chat",
            model_name=str(usage.get("model") or getattr(_main().generator, "model_name", "gemini-2.5-flash")),
            prompt_tokens=int(usage.get("promptTokens") or estimate_tokens_from_text(message, 60)),
            completion_tokens=int(usage.get("completionTokens") or estimate_tokens_from_text(reply_text, 25)),
        )

    return {
        "success": True,
        "traceId": trace_id,
        "reply": reply_text,
        "actions": actions,
        "suggestedActions": suggestions,
        "ragSources": rag_sources,
    }


@router.post("/chat/stream")
@router.post("/ai/chat/stream")
async def chat_copilot_stream_endpoint(
    req: Dict[str, Any],
    request: Request,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
):
    """API Streaming SSE cho QuizGen Copilot (Quanta v3.0): Trả lời theo từng token thời gian thực."""
    sys_cfg = await asyncio.to_thread(_read_system_operational_config)
    flags = sys_cfg.get("feature_flags") or {}
    if flags.get("ai_copilot_enabled") is False:
        raise HTTPException(
            status_code=403,
            detail="Phân hệ Quanta AI Copilot hiện đang tạm đóng bởi Quản trị viên."
        )
    message = str(req.get("message") or "").strip()
    attachments = req.get("attachments") or []
    if not message and not attachments:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn hoặc tệp đính kèm không được để trống.")

    history = req.get("history") or []
    raw_ctx = req.get("context")
    context = _sanitize_untrusted_context(raw_ctx)
    is_sim_llm = _main()._is_sim_llm_request(request)
    if is_sim_llm:
        context["_sim_llm"] = True
        if isinstance(raw_ctx, dict) and isinstance(raw_ctx.get("_simPlan"), dict):
            context["_simPlan"] = raw_ctx["_simPlan"]
    else:
        context.pop("_simPlan", None)

    def _prepare_stream_state_sync():
        eff_uid = _resolve_chat_user_id(user_id, x_user_email, context, x_user_id)
        if not is_sim_llm:
            _attach_quota_summary(context, _main().enforce_token_quota(eff_uid, x_user_email or context.get("userEmail")))
        context["userId"] = eff_uid
        auth_hdr = (request.headers.get("authorization") or "").strip()
        if auth_hdr:
            context["authorization"] = auth_hdr
        _main()._populate_verified_identity(eff_uid, context)
        read_db = SessionLocal()
        try:
            loaded_hist = _main().load_authoritative_recent_history(read_db, eff_uid, history, limit=12)
            acad_mem = _main()._get_user_memory_dict(read_db, eff_uid)
        finally:
            read_db.close()
        return eff_uid, loaded_hist, acad_mem

    effective_user_id, history, academic_memory = await asyncio.to_thread(_prepare_stream_state_sync)

    persisted_att: Optional[List[Dict[str, Any]]] = None
    if attachments:
        persisted_att = await asyncio.to_thread(persist_chat_attachments, attachments)
        if persisted_att:
            context["_chatAttachments"] = persisted_att
    else:
        await _attach_recent_chat_attachments_async(context, effective_user_id, history)

    async def event_generator():
        final_event = None
        assigned_trace_id = f"tr-{uuid4().hex[:14]}"
        client_disconnected = False
        yield ": ping\n\n"
        try:
            async for ev in _main().generator.chat_with_copilot_stream(
                message=message,
                history=history,
                context=context,
                attachments=attachments,
                academic_memory=academic_memory,
            ):
                if await request.is_disconnected():
                    client_disconnected = True
                    break
                if ev.get("type") == "ping":
                    yield ": ping\n\n"
                    continue
                if ev.get("type") == "done":
                    ev["traceId"] = assigned_trace_id
                    final_event = ev
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        except Exception as exc:
            logger.warning(f"[CopilotStream] Ngoại lệ luồng chat: {exc}")
            if not client_disconnected:
                err_l = str(exc).lower()
                err_msg = (
                    "Dạ hệ thống AI Gemini (Free Tier) vừa chạm giới hạn lượt gọi/phút tạm thời. "
                    "Thầy/Cô vui lòng chờ 15–30 giây rồi gửi lại nhé ạ."
                    if any(x in err_l for x in ("429", "quota", "resource_exhausted", "rate_limit_cooldown"))
                    else "Quanta đang gặp sự cố kết nối tạm thời với mô hình AI. Thầy/Cô vui lòng thử lại sau giây lát ạ."
                )
                yield f"data: {json.dumps({'type': 'error', 'message': err_msg}, ensure_ascii=False)}\n\n"
        finally:
            context.pop("authorization", None)
            context.pop("_authHeader", None)
            if final_event is not None and not client_disconnected:
                reply_text = str(final_event.get("reply") or "").strip()
                if reply_text:
                    actions_list = final_event.get("actions", [])
                    sugg_list = final_event.get("suggestedActions", [])
                    rag_list = final_event.get("ragSources", [])
                    usage = final_event.get("usage") or {}

                    def _persist_stream_turn_sync():
                        save_db = SessionLocal()
                        try:
                            _main()._save_chat_turn(
                                save_db,
                                effective_user_id,
                                message,
                                persisted_att or attachments,
                                reply_text,
                                actions_list,
                                sugg_list,
                                rag_list,
                                context,
                                trace_id=assigned_trace_id,
                            )
                            _main()._learn_from_interaction(
                                save_db,
                                effective_user_id,
                                message,
                                context,
                                actions_list,
                            )
                            _main().record_observatory_turn(
                                save_db,
                                user_id=effective_user_id,
                                user_email=str(x_user_email or context.get("userEmail") or ""),
                                message=message,
                                context=context,
                                final_event=final_event,
                                trace_id=assigned_trace_id,
                            )
                            if not is_sim_llm:
                                _main().record_ai_token_usage(
                                    db=save_db,
                                    user_id=effective_user_id,
                                    operation="copilot_stream",
                                    model_name=str(usage.get("model") or getattr(_main().generator, "model_name", "gemini-2.5-flash")),
                                    prompt_tokens=int(usage.get("promptTokens") or estimate_tokens_from_text(message, 60)),
                                    completion_tokens=int(usage.get("completionTokens") or estimate_tokens_from_text(reply_text, 25)),
                                )
                        except Exception as save_err:
                            logger.error(f"[CopilotStream] Lỗi lưu lịch sử chat: {save_err}")
                        finally:
                            save_db.close()

                    context.pop("authorization", None)
                    context.pop("_authHeader", None)
                    await asyncio.to_thread(_persist_stream_turn_sync)
                    _main()._spawn_background_task(
                        _main().update_rolling_conversation_summary(effective_user_id, _main().generator, skip_llm=is_sim_llm)
                    )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
