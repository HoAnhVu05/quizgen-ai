# -*- coding: utf-8 -*-
"""Async question-generation job runner and preflight checks for ai-service."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .ai_helpers import _read_system_operational_config
from .cache import cache
from .database import SessionLocal
from .models import AIGenerationJobDB, GenerateRequest
from .prompts import DOMAIN_PROMPT_MAP, detect_domain
from .quality_guard import is_valid_academic_chunk, sample_chunks_uniformly
from .token_quota import (
    enforce_token_quota,
    estimate_tokens_from_text,
    record_ai_token_usage,
    resolve_canonical_user,
)

logger = logging.getLogger("ai-service")


def _main():
    return sys.modules[f"{__package__}.main"]


async def _execute_generation_job(
    req: GenerateRequest,
    effective_user_id: str,
    job_id: str,
    rate_limit_max: int,
    remaining: int,
    db: Session,
) -> Dict[str, Any]:
    """Lõi sinh câu hỏi dùng chung cho cả /generate (đồng bộ) và /generate-async (chống timeout Cloudflare 100s)."""
    document_ids = req.get_document_ids()
    document_id = document_ids[0] if document_ids else req.get_document_id()
    bloom_matrix = req.get_bloom_matrix()
    blueprint = req.get_blueprint()

    total_req = sum(bloom_matrix.values())
    if blueprint and blueprint.get("sections"):
        bp_total = sum(int(s.get("totalQuestions") or s.get("total_questions") or 0) for s in blueprint["sections"])
        is_custom_bp = bool(
            blueprint.get("isCustom") or
            blueprint.get("is_custom") or
            len(blueprint.get("sections", [])) > 1 or
            any(s.get("questionType") != "SINGLE_CHOICE" for s in blueprint.get("sections", []))
        )
        if is_custom_bp and bp_total > 0:
            total_req = bp_total
        elif total_req == 0 and bp_total > 0:
            total_req = bp_total

    job = db.query(AIGenerationJobDB).filter(AIGenerationJobDB.id == job_id).first()
    if not job:
        job = AIGenerationJobDB(
            id=job_id,
            user_id=effective_user_id,
            document_id=document_id,
            chapters=req.chapters,
            bloom_matrix=bloom_matrix,
            total_requested=total_req,
            status="processing",
            created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        )
        db.add(job)
        db.commit()

    # 2. Lấy metadata & chunks thực tế song song bằng 1 httpx.AsyncClient dùng chung (không gọi trùng chunks?limit=500!)
    target_docs = [str(d) for d in (document_ids or ([document_id] if document_id else [])) if d]
    doc_meta_map: Dict[str, Dict[str, Any]] = {}
    client_doc_name = getattr(req, "document_name", None) or getattr(req, "documentName", None) or ""
    if client_doc_name and document_id:
        doc_meta_map[str(document_id)] = {"name": str(client_doc_name), "versionNumber": 1}

    from .quanta_v3.executors.common import build_internal_headers
    doc_hdrs = build_internal_headers(effective_user_id, "", "", None)
    query_text = " ".join(req.chapters) if req.chapters else (client_doc_name or "kiến thức học thuật")
    primary_chapter = req.chapters[0] if req.chapters else "Nội dung trích xuất"
    rag_top_k = 20 if total_req > 25 else max(10, min(18, total_req))
    per_doc_quota = max(12, total_req // max(1, len(target_docs)))
    doc_all_chunks_by_id: Dict[str, List[Dict[str, Any]]] = {}

    async def _fetch_doc_bundle(shared_client: Any, d_id: str) -> Dict[str, Any]:
        meta: Optional[Dict[str, Any]] = doc_meta_map.get(d_id) if doc_meta_map.get(d_id, {}).get("name") else None
        async def _get_meta() -> None:
            nonlocal meta
            if meta is not None:
                return
            try:
                d_res = await shared_client.get(f"{_main().DOCUMENT_SERVICE_URL}/documents/{d_id}", headers=doc_hdrs, timeout=3.0)
                if d_res.status_code == 403:
                    raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập giáo trình riêng tư này.")
                if d_res.status_code == 200:
                    d_json = d_res.json()
                    if isinstance(d_json, dict) and d_json.get("name"):
                        meta = {"name": str(d_json.get("name")), "versionNumber": int(d_json.get("versionNumber") or d_json.get("version_number") or 1)}
            except HTTPException:
                raise
            except Exception:
                pass
        async def _get_rag() -> List[Dict[str, Any]]:
            try:
                res = await shared_client.post(f"{_main().RAG_SERVICE_URL}/query-context", headers=doc_hdrs, json={"query": query_text, "document_id": d_id, "chapters": req.chapters, "top_k": rag_top_k}, timeout=10.0)
                if res.status_code == 200:
                    return res.json().get("chunks", []) or []
            except Exception as e:
                print(f"[AI-SERVICE] Cảnh báo kết nối RAG Service cho {d_id}: {e}")
            return []
        async def _get_all_chunks() -> List[Dict[str, Any]]:
            collected: List[Dict[str, Any]] = []
            try:
                for page_off in (0, 500, 1000):
                    c_res = await shared_client.get(f"{_main().DOCUMENT_SERVICE_URL}/documents/{d_id}/chunks?limit=500&offset={page_off}", headers=doc_hdrs, timeout=6.0)
                    if c_res.status_code != 200:
                        break
                    batch_c = c_res.json().get("chunks", []) or []
                    collected.extend(batch_c)
                    if len(batch_c) < 500:
                        break
            except Exception as e:
                print(f"[AI-SERVICE] Cảnh báo kết nối Document Service cho {d_id}: {e}")
            return collected
        _, rag_c, all_c = await asyncio.gather(_get_meta(), _get_rag(), _get_all_chunks())
        return {"doc_id": d_id, "meta": meta, "rag_chunks": rag_c, "all_chunks": all_c}

    bundles: List[Dict[str, Any]] = []
    if target_docs:
        async with _main().httpx.AsyncClient(timeout=10.0) as shared_http:
            bundles = list(await asyncio.gather(*[_fetch_doc_bundle(shared_http, d_id) for d_id in target_docs]))
    for b in bundles:
        if b["meta"]:
            doc_meta_map[b["doc_id"]] = b["meta"]
        doc_all_chunks_by_id[b["doc_id"]] = b["all_chunks"]

    missing_meta_ids = [d_id for d_id in target_docs if not doc_meta_map.get(d_id, {}).get("name")]
    if missing_meta_ids:
        try:
            from .quanta_v3.dev_db_fallback import fallback_get_documents_by_ids
            doc_rows = await asyncio.to_thread(fallback_get_documents_by_ids, missing_meta_ids, "id, name, version_number")
            for dr in (doc_rows or []):
                did_s = str(dr.get("id") or "")
                if did_s and dr.get("name"):
                    doc_meta_map[did_s] = {"name": str(dr["name"]), "versionNumber": int(dr.get("version_number") or 1)}
        except Exception:
            pass
    textbook_name = doc_meta_map.get(str(document_id), {}).get("name") or client_doc_name or f"Tài liệu #{document_id}"

    retrieved_chunks: List[Dict[str, Any]] = []
    chunk_doc_map: Dict[str, Dict[str, Any]] = {}
    sampling_meta: Dict[str, Any] = {
        "samplingMode": "hybrid_rag",
        "sampledChaptersCount": len(req.chapters or []),
        "sampledChunksCount": 0,
    }

    # [SCRUM-145] Tổng hợp chunks từ các bundles đã tải song song (Stratified Sampling nếu >25 câu hoặc RAG rỗng)
    for b in bundles:
        d_id = b["doc_id"]
        rag_chunks = b["rag_chunks"]
        doc_all_chunks = b["all_chunks"]
        if doc_all_chunks and (total_req > 25 or not rag_chunks):
            sampled_doc_chunks, doc_sampling_meta = sample_chunks_uniformly(
                all_doc_chunks=doc_all_chunks,
                selected_chapters=req.chapters or [],
                total_questions=per_doc_quota,
                rag_chunks=rag_chunks,
            )
            d_chunks = sampled_doc_chunks
            sampling_meta["samplingMode"] = doc_sampling_meta.get("samplingMode", sampling_meta["samplingMode"])
            sampling_meta["sampledChaptersCount"] = max(
                sampling_meta["sampledChaptersCount"],
                int(doc_sampling_meta.get("sampledChaptersCount") or 0),
            )
        else:
            d_chunks = rag_chunks

        d_name = doc_meta_map.get(d_id, {}).get("name") or f"Tài liệu #{d_id}"
        d_ver = int(doc_meta_map.get(d_id, {}).get("versionNumber") or 1)
        for ch in (d_chunks or []):
            if not isinstance(ch, dict):
                continue
            ch["document_id"] = d_id
            ch["documentId"] = d_id
            ch["textbook_name"] = d_name
            ch["textbookName"] = d_name
            ch["version_number"] = d_ver
            cid = str(ch.get("chunkId") or ch.get("id") or ch.get("chunk_id") or "").strip()
            if cid:
                chunk_doc_map[cid] = {"documentId": d_id, "textbookName": d_name, "versionNumber": d_ver}
        if d_chunks:
            retrieved_chunks.extend(d_chunks)

    # Lọc bỏ triệt để các chunk rác mục lục (chứa chuỗi dấu chấm .....) hoặc trang bìa xuất bản
    if retrieved_chunks:
        valid_academic_chunks = [c for c in retrieved_chunks if is_valid_academic_chunk(c)]
        if valid_academic_chunks:
            retrieved_chunks = valid_academic_chunks
    sampling_meta["sampledChunksCount"] = len(retrieved_chunks)

    if not retrieved_chunks:
        job.status = "failed"
        job.error_message = f"Tài liệu '{textbook_name}' chưa có dữ liệu văn bản để sinh câu hỏi."
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=f"Không tìm thấy nội dung văn bản nào từ tài liệu '{textbook_name}' để sinh câu hỏi. Vui lòng kiểm tra lại tài liệu đã tải lên."
        )

    # Tái sử dụng doc_all_chunks_by_id đã cache để ghép hình ảnh (0 HTTP call trùng!)
    page_images_map: Dict[tuple, List[Dict[str, Any]]] = {}
    cid_images_map: Dict[str, List[Dict[str, Any]]] = {}
    for d_id in target_docs:
        for c in (doc_all_chunks_by_id.get(d_id) or []):
            c_imgs = c.get("images") or []
            if not c_imgs:
                continue
            tagged_imgs = [
                {**im, "document_id": d_id, "documentId": d_id} if isinstance(im, dict) else im
                for im in c_imgs
            ]
            c_cid = str(c.get("chunkId") or c.get("id") or "")
            if c_cid:
                cid_images_map[c_cid] = tagged_imgs
            c_pnum = c.get("pageNumber") or c.get("page_number")
            if c_pnum is not None:
                pk = (str(d_id), int(c_pnum)) if str(c_pnum).isdigit() else (str(d_id), str(c_pnum))
                existing = page_images_map.setdefault(pk, [])
                seen_u = {str(x.get("url") or x.get("image_url") or "") for x in existing if isinstance(x, dict)}
                for im in tagged_imgs:
                    u = str(im.get("url") or im.get("image_url") or "") if isinstance(im, dict) else ""
                    if not u or u not in seen_u:
                        existing.append(im)
                        if u:
                            seen_u.add(u)

    for r_chunk in retrieved_chunks:
        if r_chunk.get("images"):
            continue
        r_doc_id = str(r_chunk.get("document_id") or r_chunk.get("documentId") or document_id)
        cid = str(r_chunk.get("chunkId") or r_chunk.get("id") or r_chunk.get("chunk_id") or "")
        pnum = r_chunk.get("pageNumber") or r_chunk.get("page_number")
        pk = (r_doc_id, int(pnum)) if (pnum is not None and str(pnum).isdigit()) else (r_doc_id, str(pnum))
        imgs = cid_images_map.get(cid) or page_images_map.get(pk, [])
        if imgs:
            r_chunk["images"] = imgs
            r_chunk["associated_images"] = imgs

    # 3. Kích hoạt sinh câu hỏi bằng LLM Gemini hoặc Fallback ma trận chuẩn / Blueprint
    try:
        run_metrics, metrics_tok = _main().generator.begin_run_metrics()
        try:
            if job_id in _main()._CANCELLED_JOBS:
                raise asyncio.CancelledError(f"Job {job_id} was cancelled before generation.")
            questions = await _main().generator.generate_questions_from_context(
                chunks=retrieved_chunks,
                bloom_matrix=bloom_matrix,
                document_id=document_id,
                chapter_name=primary_chapter,
                textbook_name=textbook_name,
                images=req.get_images(),
                pedagogical_prompt=req.get_pedagogical_prompt(),
                domain=req.get_domain(),
                blueprint=blueprint,
                chunk_doc_map=chunk_doc_map,
                doc_meta_map=doc_meta_map,
            )
            p_tok = int(run_metrics.get("prompt_tokens") or 0)
            c_tok = int(run_metrics.get("completion_tokens") or 0)
            critic_audit = dict(run_metrics.get("critic_audit") or {})
        finally:
            _main().generator.end_run_metrics(metrics_tok)

        if job_id in _main()._CANCELLED_JOBS:
            job.status = "cancelled"
            job.error_message = "Đã hủy sinh đề theo yêu cầu của giảng viên."
            job.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
            _main()._CANCELLED_JOBS.discard(job_id)
            raise asyncio.CancelledError(f"Job {job_id} cancelled after generation.")

        # Cập nhật kết quả Job & token LLM thực tế vào DB
        if p_tok + c_tok == 0 and len(questions) > 0:
            chunks_len = sum(len((c.get("text") or c.get("text_snippet") or "")) for c in (retrieved_chunks or []))
            p_tok = max(350, chunks_len // 4)
            c_tok = max(120, len(json.dumps(questions, ensure_ascii=False)) // 4)
        job.status = "completed"
        job.total_generated = len(questions)
        job.prompt_tokens = p_tok
        job.completion_tokens = c_tok
        job.result_json = json.dumps(questions, ensure_ascii=False)
        job.pedagogical_prompt = (req.get_pedagogical_prompt() or "").strip() or None
        job.domain = (req.get_domain() or "auto").strip()
        if blueprint:
            job.blueprint_json = json.dumps(blueprint, ensure_ascii=False)
        if getattr(_main().generator, "model_name", None):
            job.model_version = _main().generator.model_name
        job.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()

        requested_domain = (req.get_domain() or "auto").strip().lower()
        sample_context_txt = " ".join((c.get("text") or c.get("text_snippet") or "")[:400] for c in retrieved_chunks[:6])
        effective_domain = (
            requested_domain
            if requested_domain in DOMAIN_PROMPT_MAP
            else detect_domain(sample_context_txt, textbook_name)
        )
        pedagogical_txt = (req.get_pedagogical_prompt() or "").strip()

        available_imgs_set = set()
        for im in (req.get_images() or []):
            if isinstance(im, dict) and (im.get("url") or im.get("image_url") or im.get("id")):
                available_imgs_set.add(str(im.get("url") or im.get("image_url") or im.get("id")))
        for c in retrieved_chunks:
            for im in (c.get("associated_images") or c.get("images") or []):
                if isinstance(im, dict) and (im.get("url") or im.get("image_url") or im.get("id")):
                    available_imgs_set.add(str(im.get("url") or im.get("image_url") or im.get("id")))

        fallback_count = int(critic_audit.get("fallbackCount") or sum(1 for q in questions if q.get("isFallback")))
        critic_flagged = int(critic_audit.get("criticFlaggedCount") or sum(1 for q in questions if q.get("needsReview")))
        critic_passed = int(critic_audit.get("criticPassedCount") or max(0, len(questions) - critic_flagged))

        images_used_count = sum(1 for q in questions if q.get("hasImage") or q.get("imageUrl"))
        notices: List[str] = []
        if pedagogical_txt and any(k in pedagogical_txt.lower() for k in ("hình", "sơ đồ", "đồ thị", "biểu đồ", "ảnh")) and len(available_imgs_set) == 0:
            notices.append("Chương/tài liệu đã chọn không có hình vẽ bóc tách nên câu hỏi được sinh hoàn toàn từ nội dung chữ.")
        if total_req > 0 and len(questions) < total_req:
            notices.append(f"Số câu thực sinh ({len(questions)}) thấp hơn mức yêu cầu ({total_req}) do giới hạn ngữ cảnh.")
        if fallback_count > 0:
            notices.append(f"CẢNH BÁO ĐỎ: Có {fallback_count} câu dùng mẫu dự phòng vì AI quá tải/lỗi ở phần tương ứng — đã gắn cờ đỏ để thầy/cô sửa hoặc sinh lại ở Bước 3.")
        if critic_flagged > fallback_count:
            notices.append(f"AI Critic & Bộ kiểm tra độc lập gắn cờ {critic_flagged - fallback_count} câu cần rà lại đáp án/LaTeX trước khi chốt.")

        return {
            "success": True,
            "jobId": job_id,
            "document_id": document_id,
            "documentId": document_id,
            "documentName": textbook_name,
            "totalGenerated": len(questions),
            "questions": questions,
            "generationAudit": {
                "requestedCount": total_req,
                "generatedCount": len(questions),
                "domainRequested": requested_domain,
                "effectiveDomain": effective_domain,
                "pedagogicalPromptProvided": bool(pedagogical_txt),
                "pedagogicalPromptSnippet": pedagogical_txt[:120],
                "availableImagesCount": len(available_imgs_set),
                "imagesUsedCount": images_used_count,
                "samplingMode": sampling_meta.get("samplingMode"),
                "sampledChaptersCount": sampling_meta.get("sampledChaptersCount"),
                "sampledChunksCount": sampling_meta.get("sampledChunksCount"),
                "criticEnabled": bool(critic_audit.get("criticEnabled")),
                "criticPassedCount": critic_passed,
                "criticFlaggedCount": critic_flagged,
                "fallbackCount": fallback_count,
                "notices": notices,
            },
            "rateLimit": {
                "limit": rate_limit_max,
                "remaining": remaining
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        job.status = "failed"
        job.error_message = str(e)
        db.commit()
        raise HTTPException(status_code=500, detail=f"Lỗi khi sinh câu hỏi AI: {str(e)}")


def _prepare_generation_preflight(
    req: GenerateRequest,
    user_id: Optional[str],
    x_user_id: Optional[str],
    x_user_email: Optional[str],
    db: Session,
) -> tuple[str, str, int, int]:
    effective_user_id, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
    enforce_token_quota(effective_user_id, x_user_email)
    sys_cfg = _read_system_operational_config()
    peak_mode = bool(sys_cfg.get("peak_exam_mode", False))
    base_rate = int(os.getenv("AI_RATE_LIMIT_PER_MINUTE", "10"))
    rate_limit_max = base_rate * 2 if peak_mode else base_rate
    allowed, remaining = cache.check_ai_rate_limit(user_id=effective_user_id, limit=rate_limit_max, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Bạn đã vượt quá giới hạn {rate_limit_max} yêu cầu sinh đề / phút. Vui lòng thử lại sau giây lát.",
            headers={
                "X-RateLimit-Limit": str(rate_limit_max),
                "X-RateLimit-Remaining": "0",
                "Retry-After": "60"
            }
        )
    document_ids = req.get_document_ids()
    document_id = document_ids[0] if document_ids else req.get_document_id()
    bloom_matrix = req.get_bloom_matrix()
    blueprint = req.get_blueprint()
    total_req = sum(bloom_matrix.values())
    if blueprint and blueprint.get("sections"):
        bp_total = sum(int(s.get("totalQuestions") or s.get("total_questions") or 0) for s in blueprint["sections"])
        is_custom_bp = bool(
            blueprint.get("isCustom") or
            blueprint.get("is_custom") or
            len(blueprint.get("sections", [])) > 1 or
            any(s.get("questionType") != "SINGLE_CHOICE" for s in blueprint.get("sections", []))
        )
        if (is_custom_bp and bp_total > 0) or (total_req == 0 and bp_total > 0):
            total_req = bp_total

    job_id = f"job-{datetime.now(timezone.utc).replace(tzinfo=None).strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:6]}"
    job = AIGenerationJobDB(
        id=job_id,
        user_id=effective_user_id,
        document_id=document_id,
        chapters=req.chapters,
        bloom_matrix=bloom_matrix,
        total_requested=total_req,
        status="processing",
        pedagogical_prompt=(req.get_pedagogical_prompt() or "").strip() or None,
        domain=(req.get_domain() or "auto").strip(),
        blueprint_json=json.dumps(blueprint, ensure_ascii=False) if blueprint else None,
        is_deleted=0,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None)
    )
    db.add(job)
    db.commit()
    return effective_user_id, job_id, rate_limit_max, remaining
