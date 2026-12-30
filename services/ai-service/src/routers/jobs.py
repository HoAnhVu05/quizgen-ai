# -*- coding: utf-8 -*-
"""Generation job history, polling, question list, and cancellation routes."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..ai_helpers import VN_TZ, _assert_job_owner
from ..auth import _is_trusted_gateway, get_current_user_id, get_optional_user_id
from ..cache import cache
from ..database import get_db
from ..models import AIGenerationJobDB
from ..token_quota import resolve_canonical_user

logger = logging.getLogger("ai-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.get("/history")
@router.get("/jobs")
def get_generation_history(
    limit: int = 30,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db)
):
    """Tra cứu danh sách lịch sử các đợt sinh câu hỏi AI (lọc owner & loại bản soft-delete)."""
    eff_limit = max(1, min(100, int(limit or 30)))
    role_l = str(x_user_role or "").strip().lower() if _is_trusted_gateway(x_internal_gateway_secret) else ""
    query = db.query(AIGenerationJobDB).filter(
        or_(AIGenerationJobDB.is_deleted == 0, AIGenerationJobDB.is_deleted.is_(None))
    )
    if role_l not in ("admin", "super_admin"):
        effective_uid, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
        query = query.filter(AIGenerationJobDB.user_id == effective_uid)
    jobs = query.order_by(AIGenerationJobDB.created_at.desc()).limit(eff_limit).all()

    doc_names_map: Dict[str, str] = {}
    try:
        from sqlalchemy import text
        doc_ids = list({j.document_id for j in jobs if j.document_id})
        if doc_ids:
            rows = db.execute(text("SELECT id, name FROM documents.documents")).fetchall()
            for r in rows:
                if r[0] and r[1]:
                    doc_names_map[str(r[0])] = str(r[1])
    except Exception:
        pass

    out = []
    for job in jobs:
        bp_obj = None
        if getattr(job, "blueprint_json", None):
            try:
                bp_obj = json.loads(job.blueprint_json)
            except Exception:
                bp_obj = None
        out.append({
            "id": job.id,
            "jobId": job.id,
            "userId": job.user_id,
            "documentId": job.document_id,
            "documentName": doc_names_map.get(str(job.document_id or ""), f"Tài liệu #{job.document_id}"),
            "chapters": job.chapters or [],
            "bloomMatrix": job.bloom_matrix or {},
            "pedagogicalPrompt": getattr(job, "pedagogical_prompt", None) or "",
            "domain": getattr(job, "domain", None) or "auto",
            "blueprint": bp_obj,
            "hasQuestions": bool(getattr(job, "result_json", None)),
            "totalRequested": job.total_requested,
            "totalGenerated": job.total_generated,
            "status": job.status,
            "errorMessage": job.error_message,
            "createdAt": job.created_at.isoformat() if job.created_at else None,
            "completedAt": job.completed_at.isoformat() if job.completed_at else None,
        })
    return out


@router.post("/jobs/{job_id}/cancel")
@router.post("/ai/jobs/{job_id}/cancel")
def cancel_generation_job(
    job_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db),
):
    """Hủy tác vụ sinh đề đang chạy (check owner, hủy asyncio task và cập nhật DB + cache)."""
    job = db.query(AIGenerationJobDB).filter(AIGenerationJobDB.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy Job {job_id}")
    effective_uid, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
    safe_role = x_user_role if _is_trusted_gateway(x_internal_gateway_secret) else None
    _assert_job_owner(job, effective_uid, safe_role)
    if job.status in ("completed", "failed"):
        return {"ok": True, "jobId": job_id, "status": job.status, "message": "Tác vụ đã kết thúc trước đó."}
    _main()._CANCELLED_JOBS.add(job_id)
    bg_task = _main()._BACKGROUND_TASKS.get(job_id)
    if bg_task and not bg_task.done():
        bg_task.cancel()
    job.status = "cancelled"
    job.error_message = "Đã hủy sinh đề theo yêu cầu của giảng viên."
    job.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    cache.set_json(f"ai:gen_job:{job_id}", {"status": "cancelled", "error": job.error_message}, ttl=3600)
    return {"ok": True, "jobId": job_id, "status": "cancelled", "message": "Đã hủy tác vụ sinh đề thành công."}


@router.get("/jobs/{job_id}/questions")
@router.get("/ai/jobs/{job_id}/questions")
def get_job_questions(
    job_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    """Tải lại danh sách câu hỏi bền vững của 1 đợt sinh từ DB `result_json` (fallback cache)."""
    job = db.query(AIGenerationJobDB).filter(AIGenerationJobDB.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy Job {job_id}")
    effective_uid, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
    _assert_job_owner(job, effective_uid, x_user_role)
    questions: List[Any] = []
    if getattr(job, "result_json", None):
        try:
            parsed = json.loads(job.result_json)
            if isinstance(parsed, list):
                questions = parsed
            elif isinstance(parsed, dict) and isinstance(parsed.get("questions"), list):
                questions = parsed["questions"]
        except Exception:
            questions = []
    if not questions:
        cached_job = cache.get_json(f"ai:gen_job:{job_id}") or {}
        res = cached_job.get("result") if isinstance(cached_job, dict) else None
        if isinstance(res, dict) and isinstance(res.get("questions"), list):
            questions = res["questions"]
    return {
        "ok": True,
        "jobId": job_id,
        "status": job.status,
        "questions": questions,
        "totalGenerated": len(questions),
    }


@router.delete("/history/{job_id}")
@router.delete("/ai/history/{job_id}")
def delete_generation_history(
    job_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db),
):
    """Xóa mềm lịch sử sinh đề (soft-delete giữ nguyên dòng `prompt_tokens`/`completion_tokens` cho `token_quota`)."""
    job = db.query(AIGenerationJobDB).filter(AIGenerationJobDB.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy bản ghi lịch sử {job_id}")
    effective_uid, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
    safe_role = x_user_role if _is_trusted_gateway(x_internal_gateway_secret) else None
    _assert_job_owner(job, effective_uid, safe_role)
    job.is_deleted = 1
    db.commit()
    return {"ok": True, "jobId": job_id, "deleted": True}


@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db),
):
    """Tra cứu trạng thái tiến trình Job sinh đề (kèm owner check và fallback DB `result_json`)."""
    cached_job = cache.get_json(f"ai:gen_job:{job_id}")
    job = db.query(AIGenerationJobDB).filter(AIGenerationJobDB.id == job_id).first()
    if not job and not cached_job:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy Job {job_id}")
    effective_uid, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
    safe_role = x_user_role if _is_trusted_gateway(x_internal_gateway_secret) else None
    if job:
        _assert_job_owner(job, effective_uid, safe_role)
    elif cached_job and cached_job.get("userId"):
        role_l = str(safe_role or "").strip().lower()
        if role_l not in ("admin", "super_admin") and str(cached_job.get("userId")) != str(effective_uid):
            raise HTTPException(status_code=403, detail="Bạn không có quyền xem tiến trình tác vụ này.")
    eff_status = job.status if (job and job.status == "cancelled") else ((cached_job or {}).get("status") or (job.status if job else "processing"))
    payload: Dict[str, Any] = {
        "jobId": job.id if job else job_id,
        "status": eff_status,
        "documentId": job.document_id if job else None,
        "totalRequested": job.total_requested if job else 0,
        "totalGenerated": job.total_generated if job else 0,
        "errorMessage": (job.error_message if (job and job.status == "cancelled") else ((cached_job or {}).get("error") or (job.error_message if job else None))),
        "statusCode": (cached_job or {}).get("statusCode"),
        "createdAt": job.created_at.isoformat() if (job and job.created_at) else None,
        "completedAt": job.completed_at.isoformat() if (job and job.completed_at) else None,
    }
    if cached_job and cached_job.get("result") is not None:
        payload["result"] = cached_job["result"]
    elif job and job.status == "completed" and getattr(job, "result_json", None):
        try:
            qs_db = json.loads(job.result_json)
            if isinstance(qs_db, list):
                payload["result"] = {
                    "success": True,
                    "jobId": job.id,
                    "questions": qs_db,
                    "totalGenerated": len(qs_db),
                    "documentId": job.document_id,
                }
        except Exception:
            pass
    return payload
