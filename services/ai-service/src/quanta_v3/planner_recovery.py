# -*- coding: utf-8 -*-
"""Quanta v3 planner recovery facade (re-exports all flat submodules)."""
from __future__ import annotations
import asyncio, json, time
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Sequence, Tuple
from uuid import uuid4
from google.genai import types
from .planner_recovery_clarify import (
    DEFAULT_CLARIFY_QUESTION, build_clarify_action, build_prior_obs_block,
    normalize_clarify_options, pack_clarify_session, restore_clarify_resume_state,
    save_clarify_session_if_ready, unpack_clarify_resume,
)
from .planner_recovery_groups import (
    _build_group_clarify_options_payload, _extract_group_candidates_from_outputs,
    _pick_balanced_group_options, complete_group_clarify_options,
    guard_ambiguous_round2_write, maybe_resolve_group_clarify,
)
from .planner_recovery_loop import (
    _RECOVERABLE_ERROR_EXACT, _RECOVERABLE_ERROR_PREFIXES, _TERMINAL_ERROR_EXACT,
    _TERMINAL_ERROR_PREFIXES, _TERMINAL_ERROR_SUFFIXES, _build_pre_mutation_seed_res,
    _has_succeeded_write_step, build_read_error_retry_content,
    execute_plan_with_bounded_recovery, format_turn_tool_trace,
    is_recoverable_error_code, make_step_trace_entry, resolve_control_mode_turn,
    seed_seen_calls_from_prior, should_retry_read_error,
)
from .planner_recovery_calls import (
    _PER_TOOL_CAP_EXEMPT, _PLANNER_CTRL_MAP, _canonical_call_sig,
    build_read_round_response_parts, canonical_call_sig, cap_phase1_tool_response,
    maybe_discover_and_replan_from_readonly, normalize_planner_fn_name,
    partition_planner_fn_calls, split_duplicate_read_calls,
)
