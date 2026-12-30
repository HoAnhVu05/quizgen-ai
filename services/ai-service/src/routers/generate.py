# -*- coding: utf-8 -*-
"""Bloom presets, token quota, and question generation endpoints."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai_helpers import _CANCELLED_JOBS, _is_sim_llm_request
from ..auth import get_optional_user_id
from ..cache import cache
from ..database import SessionLocal, get_db
from ..models import AIGenerationJobDB, BloomPresetDB, GenerateRequest
from ..token_quota import (
    enforce_token_quota,
    estimate_tokens_from_text,
    get_user_token_quota_status,
    record_ai_token_usage,
    resolve_canonical_user,
)

logger = logging.getLogger("ai-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.get("/presets")
def get_presets(db: Session = Depends(get_db)):
    presets = db.query(BloomPresetDB).all()
    return presets


def _require_effective_user_in_prod(effective_user_id: str) -> None:
    if not str(effective_user_id or "").strip():
        import os as _os
        if _os.getenv("ENVIRONMENT", "development").strip().lower() not in ("development", "dev", "local"):
            raise HTTPException(status_code=401, detail="Vui lòng đăng nhập để sử dụng tính năng AI.")


@router.get("/token-quota")
@router.get("/ai/token-quota")
def get_my_token_quota(
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    query_user_id: Optional[str] = Query(None, alias="user_id"),
    query_email: Optional[str] = Query(None, alias="email"),
):
    from ..auth import _is_trusted_gateway
    trusted_role = str(x_user_role or "").strip().lower() if _is_trusted_gateway(x_internal_gateway_secret) else ""
    is_admin = trusted_role in ("admin", "super_admin")
    raw_uid = (query_user_id or user_id or x_user_id) if is_admin else (user_id or x_user_id)
    raw_email = (query_email or x_user_email) if is_admin else x_user_email
    if not (raw_uid or raw_email):
        _require_effective_user_in_prod("")
        return get_user_token_quota_status("", None)
    canonical_uid, _ = resolve_canonical_user(raw_uid, raw_uid, raw_email)
    return get_user_token_quota_status(canonical_uid, raw_email)




@router.post("/generate")
@router.post("/generate-questions")
async def generate_questions(
    req: GenerateRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db)
):
    effective_user_id, job_id, rate_limit_max, remaining = _main()._prepare_generation_preflight(
        req, user_id, x_user_id, x_user_email, db
    )
    _require_effective_user_in_prod(effective_user_id)
    return await _main()._execute_generation_job(req, effective_user_id, job_id, rate_limit_max, remaining, db)


@router.post("/generate-async")
async def generate_questions_async(
    req: GenerateRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db)
):
    """Khởi chạy tác vụ sinh đề bất đồng bộ (trả jobId ngay <100ms để không bao giờ bị Cloudflare 100s timeout)."""
    effective_user_id, job_id, rate_limit_max, remaining = _main()._prepare_generation_preflight(
        req, user_id, x_user_id, x_user_email, db
    )
    _require_effective_user_in_prod(effective_user_id)

    async def _bg_runner():
        bg_db = SessionLocal()
        try:
            res_payload = await _main()._execute_generation_job(req, effective_user_id, job_id, rate_limit_max, remaining, bg_db)
            if job_id in _CANCELLED_JOBS:
                _CANCELLED_JOBS.discard(job_id)
                cache.set_json(f"ai:gen_job:{job_id}", {"status": "cancelled", "userId": effective_user_id, "error": "Đã hủy sinh đề theo yêu cầu."}, ttl=3600)
                return
            cache.set_json(f"ai:gen_job:{job_id}", {"status": "completed", "userId": effective_user_id, "result": res_payload}, ttl=3600)
        except asyncio.CancelledError:
            _CANCELLED_JOBS.discard(job_id)
            try:
                j_row = bg_db.query(AIGenerationJobDB).filter(AIGenerationJobDB.id == job_id).first()
                if j_row and j_row.status not in ("cancelled", "completed"):
                    j_row.status = "cancelled"
                    j_row.error_message = "Đã hủy sinh đề theo yêu cầu của giảng viên."
                    j_row.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
                    bg_db.commit()
            except Exception:
                bg_db.rollback()
            cache.set_json(f"ai:gen_job:{job_id}", {"status": "cancelled", "userId": effective_user_id, "error": "Đã hủy sinh đề theo yêu cầu."}, ttl=3600)
        except HTTPException as he:
            cache.set_json(f"ai:gen_job:{job_id}", {"status": "failed", "userId": effective_user_id, "error": he.detail, "statusCode": he.status_code}, ttl=3600)
        except Exception as exc:
            cache.set_json(f"ai:gen_job:{job_id}", {"status": "failed", "userId": effective_user_id, "error": str(exc), "statusCode": 500}, ttl=3600)
        finally:
            bg_db.close()

    _main()._spawn_background_task(_bg_runner(), job_id=job_id)
    return {
        "success": True,
        "jobId": job_id,
        "status": "processing",
        "rateLimit": {"limit": rate_limit_max, "remaining": remaining},
    }

@router.post("/regenerate-question/{question_id}")
@router.post("/regenerate/{question_id}")
async def regenerate_question_endpoint(
    question_id: str,
    req: Optional[Dict[str, Any]] = None,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db)
):
    """API Màn hình 4: Tái tạo riêng lẻ 1 câu hỏi khi giảng viên yêu cầu"""
    effective_user_id, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
    _require_effective_user_in_prod(effective_user_id)
    enforce_token_quota(effective_user_id, x_user_email)
    allowed, _ = cache.check_ai_rate_limit(user_id=effective_user_id, limit=20, window_seconds=60)
    if not allowed:
        raise HTTPException(status_code=429, detail="Bạn thao tác quá nhanh. Vui lòng thử lại sau giây lát.")

    current_q = req or {}
    chunk_text = str(
        current_q.get("chunkText")
        or current_q.get("chunk_text")
        or current_q.get("sourceEvidence")
        or current_q.get("source_evidence")
        or (current_q.get("chunkContext") or {}).get("text")
        or current_q.get("explanation")
        or ""
    ).strip()
    chunk_context = {
        "id": current_q.get("sourceChunkId") or current_q.get("source_chunk_id") or "chunk-1",
        "pageNumber": current_q.get("pageNumber") or current_q.get("page_number") or 1,
        "text": chunk_text,
    }
    bloom_lvl = current_q.get("bloomLevel") or current_q.get("bloom_level") or "Thông hiểu"
    tb_name = str(current_q.get("textbookName") or current_q.get("textbook_name") or "Tài liệu học liệu")

    img_ctx = current_q.get("imageContext") or current_q.get("image_context")
    if not img_ctx and (current_q.get("hasImage") or current_q.get("has_image")):
        img_ctx = {
            "url": current_q.get("imageUrl") or current_q.get("image_url"),
            "path": current_q.get("imagePath") or current_q.get("image_path"),
            "caption": current_q.get("imageCaption") or current_q.get("image_caption"),
        }

    run_metrics, metrics_tok = _main().generator.begin_run_metrics()
    try:
        new_q = await _main().generator.regenerate_single_question(
            question_id=question_id,
            current_question=current_q,
            chunk_context=chunk_context,
            bloom_level=bloom_lvl,
            textbook_name=tb_name,
            image_context=img_ctx,
        )
        rp = int(run_metrics.get("prompt_tokens") or 0) or estimate_tokens_from_text(json.dumps(current_q, ensure_ascii=False), 120)
        rc = int(run_metrics.get("completion_tokens") or 0) or estimate_tokens_from_text(json.dumps(new_q, ensure_ascii=False), 80)
    finally:
        _main().generator.end_run_metrics(metrics_tok)
    record_ai_token_usage(
        db=db,
        user_id=effective_user_id,
        operation="regenerate",
        model_name=getattr(_main().generator, "model_name", "gemini-2.5-flash") or "gemini-2.5-flash",
        prompt_tokens=rp,
        completion_tokens=rc,
        reference_id=question_id,
    )
    return {
        "success": True,
        "question": new_q
    }
