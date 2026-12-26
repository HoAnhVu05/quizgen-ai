# -*- coding: utf-8 -*-
"""
Quanta v3.2 Project Brain Package (`services/ai-service/src/quanta_v3/`):
- Kiến trúc Dual-Brain (Right-Brain Planner + Left-Brain Deterministic Executor)
- Dynamic UI Whitelist (`ui_whitelist`)
- Unified State Snapshot & Precondition Gate (`state_snapshot`)
- 17 Composable Atomic Tools (`tools_catalog`)
- FastAPI OpenAPI Tool Bridge (`openapi_bridge`)
- Plan & Flow Executor với Variable Binding + Pause/Resume Disambiguation (`plan_executor`)
- Episodic Few-Shot Memory (`episodic_memory`)
- 3-Path Orchestrator tương thích hoàn toàn SSE contract của `copilot_agent.py` (`orchestrator`)
"""

from __future__ import annotations

QUANTA_VERSION = "3.2.0"

from .episodic_memory import format_episodic_prompt_block, record_verified_episode, retrieve_episodic_examples
from .openapi_bridge import OpenAPIToolBridge, OpenAPIToolSpec, get_openapi_bridge
from .orchestrator import run_quanta_v3, run_quanta_v3_stream
from .plan_executor import (
    ExecutionResult,
    FlowSessionStore,
    PlanExecutor,
    VariableResolutionError,
    get_flow_session_store,
    match_disambiguation_reply,
    resolve_args,
)
from .state_snapshot import (
    UnifiedStateSnapshot,
    build_unified_state_snapshot,
    check_plan_preconditions,
)
from .tools_catalog import (
    READ_TOOL_NAMES,
    V3_DOMAIN_TOOLS,
    V3_TOOLS,
    V3_TOOL_STATUS_LABELS,
    WRITE_TOOL_NAMES,
    execute_v3_tool,
    filter_v3_tool_names,
    get_v3_tool_declarations,
    route_v3_tools_for_query,
)
from .ui_whitelist import (
    get_ui_element,
    get_ui_zone,
    load_ui_whitelist,
    lookup_ui_addresses,
    resolve_ui_map_path,
    sanitize_ui_leaks,
    validate_virtual_hands_call,
)

__all__ = [
    "QUANTA_VERSION",
    # ui_whitelist
    "resolve_ui_map_path",
    "load_ui_whitelist",
    "get_ui_element",
    "get_ui_zone",
    "sanitize_ui_leaks",
    "lookup_ui_addresses",
    "validate_virtual_hands_call",
    # state_snapshot
    "UnifiedStateSnapshot",
    "build_unified_state_snapshot",
    "check_plan_preconditions",
    # tools_catalog
    "V3_TOOLS",
    "READ_TOOL_NAMES",
    "WRITE_TOOL_NAMES",
    "V3_DOMAIN_TOOLS",
    "V3_TOOL_STATUS_LABELS",
    "filter_v3_tool_names",
    "route_v3_tools_for_query",
    "get_v3_tool_declarations",
    "execute_v3_tool",
    # openapi_bridge
    "OpenAPIToolSpec",
    "OpenAPIToolBridge",
    "get_openapi_bridge",
    # plan_executor
    "ExecutionResult",
    "FlowSessionStore",
    "PlanExecutor",
    "VariableResolutionError",
    "get_flow_session_store",
    "match_disambiguation_reply",
    "resolve_args",
    # episodic_memory
    "record_verified_episode",
    "retrieve_episodic_examples",
    "format_episodic_prompt_block",
    # orchestrator
    "run_quanta_v3_stream",
    "run_quanta_v3",
]
