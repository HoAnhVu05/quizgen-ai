# -*- coding: utf-8 -*-
"""Shared runtime helpers, task registry, and config readers for ai-service."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException, Request

from .models import AIGenerationJobDB

try:
    from zoneinfo import ZoneInfo
    VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
except Exception:
    VN_TZ = timezone(timedelta(hours=7))

logger = logging.getLogger("ai-service")
_BACKGROUND_TASKS: dict[str, asyncio.Task] = {}
_CANCELLED_JOBS: set[str] = set()

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003")
DOCUMENT_SERVICE_URL = os.getenv("DOCUMENT_SERVICE_URL", "http://127.0.0.1:8002")


def _main():
    return sys.modules[f"{__package__}.main"]


def _spawn_background_task(coro, job_id: Optional[str] = None) -> asyncio.Task:
    """Spawn a tracked background asyncio task so it can be cancelled cleanly by `job_id`."""
    task = asyncio.create_task(coro)
    key = job_id or f"anon-{id(task)}"
    _BACKGROUND_TASKS[key] = task

    def _cleanup(_t: asyncio.Task) -> None:
        if _BACKGROUND_TASKS.get(key) is _t:
            _BACKGROUND_TASKS.pop(key, None)

    task.add_done_callback(_cleanup)
    return task


def _read_system_operational_config() -> Dict[str, Any]:
    try:
        from .quanta_v3.executors.common import fetch_system_master_config_sync
        return fetch_system_master_config_sync(timeout=1.0)
    except Exception:
        return {}


def _is_sim_llm_request(request: Optional[Request]) -> bool:
    """Chỉ kích hoạt LLM giả lập khi env QUANTA_ALLOW_SIM_LLM=true và request gửi X-Quanta-Sim-LLM: 1."""
    allow = os.getenv("QUANTA_ALLOW_SIM_LLM", "").strip().lower() in ("1", "true", "yes")
    if not allow or request is None:
        return False
    hdr = (request.headers.get("x-quanta-sim-llm") or "").strip().lower()
    return hdr in ("1", "true", "yes")




def _assert_job_owner(
    job: AIGenerationJobDB,
    effective_user_id: str,
    x_user_role: Optional[str] = None,
) -> None:
    role_l = str(x_user_role or "").strip().lower()
    if role_l in ("admin", "super_admin"):
        return
    if not effective_user_id or str(job.user_id or "") != str(effective_user_id):
        raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập lịch sử sinh đề của người dùng khác.")
