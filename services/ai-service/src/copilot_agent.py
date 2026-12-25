# -*- coding: utf-8 -*-
"""
Quanta v3.0 Facade (`copilot_agent.py`):
- Ủy quyền trực tiếp `run_copilot_agent` và `run_copilot_agent_stream` tới `quanta_v3.orchestrator`.
- Re-export `verify_and_sanitize_reply`, `_sanitize_for_proto`, `_generate_step_with_fallback`,
  `clear_model_cooldowns` từ `quanta_v3.llm_runtime` để tương thích ngược với `generator.py` và test.
"""

from __future__ import annotations

from typing import Any, AsyncGenerator, Dict, List, Optional

try:
    from .quanta_v3 import llm_runtime as _llm_runtime
    from .quanta_v3 import orchestrator as _orchestrator
except ImportError:
    try:
        from src.quanta_v3 import llm_runtime as _llm_runtime
        from src.quanta_v3 import orchestrator as _orchestrator
    except ImportError:
        from quanta_v3 import llm_runtime as _llm_runtime
        from quanta_v3 import orchestrator as _orchestrator

verify_and_sanitize_reply = _llm_runtime.verify_and_sanitize_reply
_sanitize_for_proto = _llm_runtime._sanitize_for_proto
_generate_step_with_fallback = _llm_runtime._generate_step_with_fallback
clear_model_cooldowns = _llm_runtime.clear_model_cooldowns


async def run_copilot_agent(
    generator: Any,
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    context: Optional[Dict[str, Any]] = None,
    attachments: Optional[List[Dict[str, Any]]] = None,
    academic_memory: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Chạy Quanta v3.0 Brain (non-streaming) và trả về reply + actions + ragSources."""
    return await _orchestrator.run_quanta_v3(
        generator=generator,
        message=message,
        history=history,
        context=context,
        attachments=attachments,
        academic_memory=academic_memory,
    )


async def run_copilot_agent_stream(
    generator: Any,
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    context: Optional[Dict[str, Any]] = None,
    attachments: Optional[List[Dict[str, Any]]] = None,
    academic_memory: Optional[Dict[str, Any]] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Async generator ủy quyền trực tiếp sang Quanta v3.0 Orchestrator."""
    async for ev in _orchestrator.run_quanta_v3_stream(
        generator=generator,
        message=message,
        history=history,
        context=context,
        attachments=attachments,
        academic_memory=academic_memory,
    ):
        yield ev


__all__ = [
    "run_copilot_agent",
    "run_copilot_agent_stream",
    "verify_and_sanitize_reply",
    "_sanitize_for_proto",
    "_generate_step_with_fallback",
    "clear_model_cooldowns",
]
