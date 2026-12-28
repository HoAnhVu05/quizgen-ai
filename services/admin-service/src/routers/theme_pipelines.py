# -*- coding: utf-8 -*-
"""Admin theme & live pipelines router (facade)."""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict

import httpx
from fastapi import APIRouter, Depends, HTTPException

from ..auth import get_current_admin
from ..shared import (
    get_ai_connection,
    get_auth_connection,
    get_doc_connection,
    get_rag_connection,
    resolve_service_base_url,
)
from .theme_pipelines_collectors import (
    _parse_iso_dt,
    collect_ai_and_batch_pipelines,
    collect_document_pipelines,
)
from .theme_pipelines_theme import (
    THEME_INFO_MAP,
    _get_showcase_media_dir,
    _sanitize_showcase_slides,
    _validate_logo_value,
    get_current_theme,
    get_showcase_media,
    router as _theme_router,
    set_current_theme,
    update_auth_showcase_slides,
    update_system_branding,
    upload_showcase_media,
)

logger = logging.getLogger("admin-service.pipelines")
router = APIRouter()
router.include_router(_theme_router)


@router.get("/pipelines/live", dependencies=[Depends(get_current_admin)])
def get_live_pipelines_endpoint():
    doc_conn = get_doc_connection()
    auth_conn = get_auth_connection()
    ai_conn = get_ai_connection()
    rag_conn = get_rag_connection()
    try:
        user_map: Dict[str, Dict[str, Any]] = {}
        if auth_conn:
            try:
                cursor = auth_conn.cursor()
                cursor.execute("SELECT id, email, full_name, role, department FROM users")
                for row in cursor.fetchall():
                    u_obj = {
                        "email": row["email"],
                        "name": row["full_name"] or row["email"],
                        "role": row["role"] or "lecturer",
                        "department": (row["department"] if "department" in row.keys() else None) or "Chưa phân khoa",
                    }
                    user_map[row["id"]] = u_obj
                    if row["email"]:
                        user_map[str(row["email"]).lower()] = u_obj
            except Exception as err:
                logger.warning("Failed loading auth users for pipelines: %s", err)

        def _resolve_user(uid: Any) -> Dict[str, Any]:
            uid_str = str(uid or "").strip()
            if uid_str in user_map:
                return user_map[uid_str]
            if uid_str.lower() in user_map:
                return user_map[uid_str.lower()]
            return {
                "name": f"Tài khoản {uid_str}" if uid_str else "Chưa xác định",
                "email": uid_str if "@" in uid_str else (uid_str or "—"),
                "role": "lecturer",
                "department": "Chưa phân khoa",
            }

        now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
        state = collect_document_pipelines(doc_conn, rag_conn, now_dt, _resolve_user)
        batch_active_count = collect_ai_and_batch_pipelines(ai_conn, now_dt, _resolve_user, state)
    finally:
        for conn in (doc_conn, auth_conn, ai_conn, rag_conn):
            if conn:
                try:
                    conn.close()
                except Exception as close_err:
                    logger.debug("Pipeline DB close warning: %s", close_err)
    documents_list = state["documents_list"]
    active_count = state["active_count"]
    completed_count = state["completed_count"]
    stalled_count = state["stalled_count"]
    parse_pages_sum = state["parse_pages_sum"]
    parse_sec_sum = state["parse_sec_sum"]
    embed_chunks_sum = state["embed_chunks_sum"]
    embed_sec_sum = state["embed_sec_sum"]
    doc_ocr_active = sum(
        1 for t in documents_list
        if t.get("type") == "document"
        and t.get("status") in ("uploading", "extracting")
        and not (t.get("isStalled") and (t.get("elapsedSeconds") is None or int(t.get("elapsedSeconds") or 0) > 1800))
    )
    rag_vec_active = batch_active_count + sum(
        1 for t in documents_list
        if t.get("type") == "document"
        and t.get("status") == "embedding"
        and not (t.get("isStalled") and (t.get("elapsedSeconds") is None or int(t.get("elapsedSeconds") or 0) > 1800))
    )
    exam_gen_active = sum(
        1 for t in documents_list
        if t.get("type") == "exam"
        and t.get("status") == "generating"
        and not (t.get("isStalled") and (t.get("elapsedSeconds") is None or int(t.get("elapsedSeconds") or 0) > 1800))
    )

    avg_parsing_vel = (
        f"{round(parse_pages_sum / parse_sec_sum, 1)} trang/s"
        if parse_sec_sum > 0 and parse_pages_sum > 0
        else "Chưa có mẫu đo"
    )
    avg_embedding_vel = (
        f"{round(embed_chunks_sum / embed_sec_sum, 1)} chunks/s"
        if embed_sec_sum > 0 and embed_chunks_sum > 0
        else "Chưa có mẫu đo"
    )

    cpu_cores = os.cpu_count() or 4
    return {
        "status": "success",
        "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "summary": {
            "activePipelines": active_count,
            "completedToday": completed_count,
            "stalledOrErrors": stalled_count,
            "totalTasks": len(documents_list),
            "activeByType": {
                "documentOcr": doc_ocr_active,
                "ragVector": rag_vec_active,
                "examAi": exam_gen_active,
            },
            "avgParsingVelocity": avg_parsing_vel,
            "avgEmbeddingVelocity": avg_embedding_vel,
            "hardwareAcceleration": f"E5 Đa ngữ INT8 · ONNX ({cpu_cores} Cores)",
            "memoryMode": "PostgreSQL + E5 Đa ngữ INT8"
        },
        "tasks": documents_list
    }


def _validate_pipeline_doc_id(document_id: str) -> str:
    clean_id = (document_id or "").strip()
    if not clean_id or not re.fullmatch(r"[A-Za-z0-9._-]+", clean_id) or ".." in clean_id:
        raise HTTPException(status_code=400, detail="Mã tài liệu không hợp lệ.")
    return clean_id


@router.post("/pipelines/{document_id}/retry", dependencies=[Depends(get_current_admin)])
async def retry_pipeline_endpoint(document_id: str):
    """Admin kích hoạt chạy lại tác vụ bị lỗi hoặc bị gián đoạn"""
    safe_id = _validate_pipeline_doc_id(document_id)
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            res = await client.post(f"{resolve_service_base_url(8002)}/documents/{safe_id}/retry")
            return res.json()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Không thể kết nối Document Service: {str(e)}")


@router.post("/pipelines/{document_id}/cancel", dependencies=[Depends(get_current_admin)])
async def cancel_pipeline_endpoint(document_id: str):
    """Admin hủy tác vụ đang chạy để giải phóng tài nguyên CPU/RAM"""
    safe_id = _validate_pipeline_doc_id(document_id)
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            res = await client.post(f"{resolve_service_base_url(8002)}/documents/{safe_id}/cancel")
            return res.json()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Không thể kết nối Document Service: {str(e)}")
