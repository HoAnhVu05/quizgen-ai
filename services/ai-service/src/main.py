import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import asyncio
from contextlib import asynccontextmanager
import json
import logging
import re
import sqlite3

logger = logging.getLogger("ai-service")
_BACKGROUND_TASKS: dict[str, asyncio.Task] = {}
_CANCELLED_JOBS: set[str] = set()
from uuid import uuid4
from typing import List, Dict, Any, Optional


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
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
except Exception:
    VN_TZ = timezone(timedelta(hours=7))

from fastapi import FastAPI, HTTPException, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse, FileResponse, Response
from sqlalchemy.orm import Session
from sqlalchemy import or_, select
import httpx

# Load .env file (both local and root directory)
try:
    from dotenv import load_dotenv
    load_dotenv()
    root_env = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.env"))
    if os.path.exists(root_env):
        load_dotenv(root_env)
except Exception:
    pass

from .database import engine, Base, get_db, SessionLocal
from .models import (
    AIGenerationJobDB,
    BloomPresetDB,
    GenerateRequest,
    CopilotChatMessageDB,
    UserAcademicMemoryDB,
)
from .generator import QuestionGenerator
from .prompts import detect_domain, DOMAIN_PROMPT_MAP
from .quality_guard import is_valid_academic_chunk, sample_chunks_uniformly
from .cache import cache
from .auth import get_current_user_id, get_optional_user_id, require_admin_actor
from .quanta_observatory import (
    backfill_traces_from_history,
    ensure_observatory_schema,
    freeze_trace_to_gate,
    get_evolution_history,
    get_observatory_overview,
    get_release_gate_report,
    list_observatory_traces,
    record_observatory_turn,
    record_user_feedback,
    resolve_trace,
    upsert_evolution_release,
)
from .quanta_observatory_episodes import (
    build_traces_export_payload,
    export_observatory_episodes_jsonl,
    list_observatory_episodes,
    set_episode_status,
    sync_jsonl_episodes_to_db,
)
from .token_quota import (
    enforce_token_quota,
    estimate_tokens_from_text,
    get_user_token_quota_status,
    record_ai_token_usage,
    resolve_canonical_user,
)
from .copilot_media import (
    CHAT_EXPORTS_DIR,
    CHAT_UPLOADS_DIR,
    build_questions_docx_bytes,
    persist_chat_attachments,
)
from .quanta_v3.llm_runtime import verify_and_sanitize_reply
from .quanta_v3.episodic_memory import backfill_verified_episodes_from_traces
from .copilot_memory import (
    ensure_ai_memory_schema,
    get_user_memory_dict,
    learn_from_interaction,
    load_authoritative_recent_history,
    reset_conversation_summary,
    update_rolling_conversation_summary,
)

app = FastAPI(title="QuizGen AI - AI Generation Service", version="1.0.0")
generator = QuestionGenerator()

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003")
DOCUMENT_SERVICE_URL = os.getenv("DOCUMENT_SERVICE_URL", "http://127.0.0.1:8002")

def startup_db():
    try:
        Base.metadata.create_all(bind=engine)
        from .models import ensure_generation_jobs_schema
        ensure_generation_jobs_schema(engine)
        ensure_ai_memory_schema(engine)
        ensure_observatory_schema(engine)
        db = SessionLocal()
        try:
            # Seed default Bloom presets
            existing = db.execute(select(BloomPresetDB).filter_by(id="preset-giua-ky")).scalar_one_or_none()
            if not existing:
                presets = [
                    BloomPresetDB(id="preset-giua-ky", name="Đề thi Giữa kỳ", description="40% Nhận biết, 40% Thông hiểu, 20% Vận dụng", nhan_biet_pct=40, thong_hieu_pct=40, van_dung_pct=20, phan_tich_pct=0, is_default=True),
                    BloomPresetDB(id="preset-cuoi-ky", name="Đề thi Cuối kỳ", description="30% Nhận biết, 40% Thông hiểu, 20% Vận dụng, 10% Phân tích", nhan_biet_pct=30, thong_hieu_pct=40, van_dung_pct=20, phan_tich_pct=10, is_default=False),
                    BloomPresetDB(id="preset-quiz-15p", name="Kiểm tra 15 phút", description="70% Nhận biết, 30% Thông hiểu", nhan_biet_pct=70, thong_hieu_pct=30, van_dung_pct=0, phan_tich_pct=0, is_default=False),
                ]
                db.add_all(presets)
                db.commit()

            # Đánh dấu các tác vụ sinh câu hỏi còn dang dở trước khi container khởi động lại là failed để không treo VM Telemetry
            orphaned_jobs = (
                db.query(AIGenerationJobDB)
                .filter(AIGenerationJobDB.status.in_(["queued", "processing", "running", "pending"]))
                .all()
            )
            if orphaned_jobs:
                now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
                for job in orphaned_jobs:
                    job.status = "failed"
                    job.error_message = job.error_message or "Tác vụ bị gián đoạn khi máy chủ khởi động lại."
                    job.completed_at = now_utc
                db.commit()
                logger.info(f"[AI-SERVICE] Recovered {len(orphaned_jobs)} orphaned generation_jobs on startup.")
            synced_hist = backfill_traces_from_history(db)
            if synced_hist:
                logger.info(f"[OBSERVATORY] Auto-backfilled {synced_hist} historical Quanta turns on startup.")
            pg_synced_eps = sync_jsonl_episodes_to_db(db)
            if pg_synced_eps:
                logger.info(f"[EPISODIC-PG] Migrated {pg_synced_eps} JSONL episodes into ai.quanta_episodic_memories.")
            synced_eps = backfill_verified_episodes_from_traces(db)
            if synced_eps:
                logger.info(f"[EPISODIC] Auto-backfilled {synced_eps} verified Quanta episodes on startup.")
        finally:
            db.close()
    except Exception as e:
        print(f"[AI-SERVICE] DB Startup Warning: {e}")


@asynccontextmanager
async def _ai_lifespan(_app: FastAPI):
    startup_db()
    yield


app.router.lifespan_context = _ai_lifespan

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


@app.get("/health")
async def health():
    try:
        sys_cfg = await asyncio.wait_for(asyncio.to_thread(_read_system_operational_config), timeout=1.0)
    except Exception:
        sys_cfg = {}
    has_key = bool(
        (os.getenv("GEMINI_API_KEYS") or "").strip()
        or (os.getenv("GEMINI_API_KEY") or "").strip()
        or any(k for k in (getattr(generator, "api_keys", None) or []) if str(k).strip())
    )
    return {
        "status": "healthy",
        "service": "ai-service",
        "llm_engine": sys_cfg.get("default_ai_model") or getattr(generator, "model_name", "gemini-2.5-flash"),
        "peak_exam_mode": bool(sys_cfg.get("peak_exam_mode", False)),
        "has_api_key": has_key,
    }

@app.get("/presets")
def get_presets(db: Session = Depends(get_db)):
    presets = db.query(BloomPresetDB).all()
    return presets


@app.get("/token-quota")
@app.get("/ai/token-quota")
def get_my_token_quota(
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    query_user_id: Optional[str] = Query(None, alias="user_id"),
    query_email: Optional[str] = Query(None, alias="email"),
):
    raw_uid = user_id or x_user_id or query_user_id
    raw_email = x_user_email or query_email
    if not (raw_uid or raw_email):
        return get_user_token_quota_status("", None)
    canonical_uid, _ = resolve_canonical_user(raw_uid, x_user_id or query_user_id, raw_email)
    return get_user_token_quota_status(canonical_uid, raw_email)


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

    # 2. Lấy metadata thực tế cho toàn bộ giáo trình mục tiêu (Multi-Document Provenance)
    target_docs = [str(d) for d in (document_ids or ([document_id] if document_id else [])) if d]
    doc_meta_map: Dict[str, Dict[str, Any]] = {}
    client_doc_name = getattr(req, "document_name", None) or getattr(req, "documentName", None) or ""
    if client_doc_name and document_id:
        doc_meta_map[str(document_id)] = {"name": str(client_doc_name), "versionNumber": 1}
    for d_id in target_docs:
        if d_id in doc_meta_map and doc_meta_map[d_id].get("name"):
            continue
        try:
            from .quanta_v3.executors.common import build_internal_headers
            hdrs = build_internal_headers(effective_user_id, "", "", None)
            async with httpx.AsyncClient(timeout=3.0) as client:
                d_res = await client.get(f"{DOCUMENT_SERVICE_URL}/documents/{d_id}", headers=hdrs)
                if d_res.status_code == 200:
                    d_json = d_res.json()
                    if isinstance(d_json, dict) and d_json.get("name"):
                        doc_meta_map[d_id] = {
                            "name": str(d_json.get("name")),
                            "versionNumber": int(d_json.get("versionNumber") or d_json.get("version_number") or 1),
                        }
        except Exception:
            pass
    missing_meta_ids = [d_id for d_id in target_docs if not doc_meta_map.get(d_id, {}).get("name")]
    if missing_meta_ids:
        try:
            from .quanta_v3.dev_db_fallback import fallback_get_documents_by_ids
            doc_rows = await asyncio.to_thread(fallback_get_documents_by_ids, missing_meta_ids, "id, name, version_number")
            for dr in (doc_rows or []):
                did_s = str(dr.get("id") or "")
                if did_s and dr.get("name"):
                    doc_meta_map[did_s] = {
                        "name": str(dr["name"]),
                        "versionNumber": int(dr.get("version_number") or 1),
                    }
        except Exception:
            pass
    textbook_name = doc_meta_map.get(str(document_id), {}).get("name") or client_doc_name or f"Tài liệu #{document_id}"

    query_text = " ".join(req.chapters) if req.chapters else (textbook_name or "kiến thức học thuật")
    primary_chapter = req.chapters[0] if req.chapters else "Nội dung trích xuất"
    retrieved_chunks: List[Dict[str, Any]] = []
    chunk_doc_map: Dict[str, Dict[str, Any]] = {}

    # [SCRUM-145] Thu thập đoạn trích (chunks) từ tất cả tài liệu đã chọn (Multi-Document + Stratified Sampling)
    rag_top_k = 20 if total_req > 25 else max(10, min(18, total_req))
    sampling_meta: Dict[str, Any] = {
        "samplingMode": "hybrid_rag",
        "sampledChaptersCount": len(req.chapters or []),
        "sampledChunksCount": 0,
    }
    per_doc_quota = max(12, total_req // max(1, len(target_docs)))

    for d_id in target_docs:
        rag_chunks: List[Dict[str, Any]] = []
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(
                    f"{RAG_SERVICE_URL}/query-context",
                    json={
                        "query": query_text,
                        "document_id": d_id,
                        "chapters": req.chapters,
                        "top_k": rag_top_k
                    }
                )
                if res.status_code == 200:
                    rag_chunks = res.json().get("chunks", [])
        except Exception as e:
            print(f"[AI-SERVICE] Cảnh báo kết nối RAG Service cho {d_id}: {e}")

        doc_all_chunks: List[Dict[str, Any]] = []
        if total_req > 25 or not rag_chunks:
            try:
                async with httpx.AsyncClient(timeout=6.0) as client:
                    c_res = await client.get(f"{DOCUMENT_SERVICE_URL}/documents/{d_id}/chunks?limit=500")
                    if c_res.status_code == 200:
                        doc_all_chunks = c_res.json().get("chunks", [])
            except Exception as e:
                print(f"[AI-SERVICE] Cảnh báo kết nối Document Service cho {d_id}: {e}")

        if doc_all_chunks:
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
                chunk_doc_map[cid] = {
                    "documentId": d_id,
                    "textbookName": d_name,
                    "versionNumber": d_ver,
                }
        if d_chunks:
            retrieved_chunks.extend(d_chunks)

    # Lọc bỏ triệt để các chunk rác mục lục (chứa chuỗi dấu chấm .....) hoặc trang bìa xuất bản
    if retrieved_chunks:
        valid_academic_chunks = [
            c for c in retrieved_chunks
            if is_valid_academic_chunk(c)
        ]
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

    # Bổ sung danh sách hình ảnh bóc tách từ Document Service (khóa theo cặp (document_id, page_number), chống trộn ảnh đa sách!)
    page_images_map: Dict[tuple, List[Dict[str, Any]]] = {}
    cid_images_map: Dict[str, List[Dict[str, Any]]] = {}
    for d_id in target_docs:
        if retrieved_chunks:
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    c_res = await client.get(f"{DOCUMENT_SERVICE_URL}/documents/{d_id}/chunks?limit=500")
                    if c_res.status_code == 200:
                        raw_chunks_data = c_res.json().get("chunks", [])
                        for c in raw_chunks_data:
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
            except Exception as enrich_err:
                print(f"[AI-SERVICE] Bỏ qua cảnh báo nạp ảnh đính kèm: {enrich_err}")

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
        run_metrics, metrics_tok = generator.begin_run_metrics()
        try:
            if job_id in _CANCELLED_JOBS:
                raise asyncio.CancelledError(f"Job {job_id} was cancelled before generation.")
            questions = await generator.generate_questions_from_context(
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
            generator.end_run_metrics(metrics_tok)

        if job_id in _CANCELLED_JOBS:
            job.status = "cancelled"
            job.error_message = "Đã hủy sinh đề theo yêu cầu của giảng viên."
            job.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
            _CANCELLED_JOBS.discard(job_id)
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
        if getattr(generator, "model_name", None):
            job.model_version = generator.model_name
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


@app.post("/generate")
@app.post("/generate-questions")
async def generate_questions(
    req: GenerateRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db)
):
    effective_user_id, job_id, rate_limit_max, remaining = _prepare_generation_preflight(
        req, user_id, x_user_id, x_user_email, db
    )
    return await _execute_generation_job(req, effective_user_id, job_id, rate_limit_max, remaining, db)


@app.post("/generate-async")
async def generate_questions_async(
    req: GenerateRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db)
):
    """Khởi chạy tác vụ sinh đề bất đồng bộ (trả jobId ngay <100ms để không bao giờ bị Cloudflare 100s timeout)."""
    effective_user_id, job_id, rate_limit_max, remaining = _prepare_generation_preflight(
        req, user_id, x_user_id, x_user_email, db
    )

    async def _bg_runner():
        bg_db = SessionLocal()
        try:
            res_payload = await _execute_generation_job(req, effective_user_id, job_id, rate_limit_max, remaining, bg_db)
            if job_id in _CANCELLED_JOBS:
                _CANCELLED_JOBS.discard(job_id)
                cache.set_json(f"ai:gen_job:{job_id}", {"status": "cancelled", "error": "Đã hủy sinh đề theo yêu cầu."}, ttl=3600)
                return
            cache.set_json(f"ai:gen_job:{job_id}", {"status": "completed", "result": res_payload}, ttl=3600)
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
            cache.set_json(f"ai:gen_job:{job_id}", {"status": "cancelled", "error": "Đã hủy sinh đề theo yêu cầu."}, ttl=3600)
        except HTTPException as he:
            cache.set_json(f"ai:gen_job:{job_id}", {"status": "failed", "error": he.detail, "statusCode": he.status_code}, ttl=3600)
        except Exception as exc:
            cache.set_json(f"ai:gen_job:{job_id}", {"status": "failed", "error": str(exc), "statusCode": 500}, ttl=3600)
        finally:
            bg_db.close()

    _spawn_background_task(_bg_runner(), job_id=job_id)
    return {
        "success": True,
        "jobId": job_id,
        "status": "processing",
        "rateLimit": {"limit": rate_limit_max, "remaining": remaining},
    }

@app.post("/regenerate-question/{question_id}")
@app.post("/regenerate/{question_id}")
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
    enforce_token_quota(effective_user_id, x_user_email)
    allowed, _ = cache.check_ai_rate_limit(user_id=effective_user_id, limit=20, window_seconds=60)
    if not allowed:
        raise HTTPException(status_code=429, detail="Bạn thao tác quá nhanh. Vui lòng thử lại sau giây lát.")

    current_q = req or {}
    chunk_context = {
        "id": current_q.get("sourceChunkId") or current_q.get("source_chunk_id") or "chunk-1",
        "pageNumber": current_q.get("pageNumber", 42)
    }
    bloom_lvl = current_q.get("bloomLevel") or current_q.get("bloom_level") or "Thông hiểu"

    img_ctx = current_q.get("imageContext") or current_q.get("image_context")
    if not img_ctx and (current_q.get("hasImage") or current_q.get("has_image")):
        img_ctx = {
            "url": current_q.get("imageUrl") or current_q.get("image_url"),
            "caption": current_q.get("imageCaption") or current_q.get("image_caption")
        }

    run_metrics, metrics_tok = generator.begin_run_metrics()
    try:
        new_q = await generator.regenerate_single_question(
            question_id=question_id,
            current_question=current_q,
            chunk_context=chunk_context,
            bloom_level=bloom_lvl,
            image_context=img_ctx
        )
        rp = int(run_metrics.get("prompt_tokens") or 0) or estimate_tokens_from_text(json.dumps(current_q, ensure_ascii=False), 120)
        rc = int(run_metrics.get("completion_tokens") or 0) or estimate_tokens_from_text(json.dumps(new_q, ensure_ascii=False), 80)
    finally:
        generator.end_run_metrics(metrics_tok)
    record_ai_token_usage(
        db=db,
        user_id=effective_user_id,
        operation="regenerate",
        model_name=getattr(generator, "model_name", "gemini-2.5-flash") or "gemini-2.5-flash",
        prompt_tokens=rp,
        completion_tokens=rc,
        reference_id=question_id,
    )
    return {
        "success": True,
        "question": new_q
    }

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


@app.get("/history")
@app.get("/jobs")
def get_generation_history(
    limit: int = 30,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db)
):
    """Tra cứu danh sách lịch sử các đợt sinh câu hỏi AI (lọc owner & loại bản soft-delete)."""
    eff_limit = max(1, min(100, int(limit or 30)))
    role_l = str(x_user_role or "").strip().lower()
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


@app.post("/jobs/{job_id}/cancel")
@app.post("/ai/jobs/{job_id}/cancel")
def cancel_generation_job(
    job_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    """Hủy tác vụ sinh đề đang chạy (check owner, hủy asyncio task và cập nhật DB + cache)."""
    job = db.query(AIGenerationJobDB).filter(AIGenerationJobDB.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy Job {job_id}")
    effective_uid, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
    _assert_job_owner(job, effective_uid, x_user_role)
    if job.status in ("completed", "failed"):
        return {"ok": True, "jobId": job_id, "status": job.status, "message": "Tác vụ đã kết thúc trước đó."}
    _CANCELLED_JOBS.add(job_id)
    bg_task = _BACKGROUND_TASKS.get(job_id)
    if bg_task and not bg_task.done():
        bg_task.cancel()
    job.status = "cancelled"
    job.error_message = "Đã hủy sinh đề theo yêu cầu của giảng viên."
    job.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    cache.set_json(f"ai:gen_job:{job_id}", {"status": "cancelled", "error": job.error_message}, ttl=3600)
    return {"ok": True, "jobId": job_id, "status": "cancelled", "message": "Đã hủy tác vụ sinh đề thành công."}


@app.get("/jobs/{job_id}/questions")
@app.get("/ai/jobs/{job_id}/questions")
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


@app.delete("/history/{job_id}")
@app.delete("/ai/history/{job_id}")
def delete_generation_history(
    job_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    """Xóa mềm lịch sử sinh đề (soft-delete giữ nguyên dòng `prompt_tokens`/`completion_tokens` cho `token_quota`)."""
    job = db.query(AIGenerationJobDB).filter(AIGenerationJobDB.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy bản ghi lịch sử {job_id}")
    effective_uid, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
    _assert_job_owner(job, effective_uid, x_user_role)
    job.is_deleted = 1
    db.commit()
    return {"ok": True, "jobId": job_id, "deleted": True}


@app.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    """Tra cứu trạng thái tiến trình Job sinh đề (kèm owner check và fallback DB `result_json`)."""
    cached_job = cache.get_json(f"ai:gen_job:{job_id}")
    job = db.query(AIGenerationJobDB).filter(AIGenerationJobDB.id == job_id).first()
    if not job and not cached_job:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy Job {job_id}")
    if job:
        effective_uid, _ = resolve_canonical_user(user_id, x_user_id, x_user_email)
        _assert_job_owner(job, effective_uid, x_user_role)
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

def _resolve_chat_user_id(
    user_id: Optional[str],
    x_user_email: Optional[str],
    context: Optional[Dict[str, Any]] = None,
    x_user_id: Optional[str] = None,
) -> str:
    ctx = context or {}
    cand_id = (user_id or x_user_id or ctx.get("userId") or "").strip() or None
    cand_email = (x_user_email or ctx.get("userEmail") or "").strip() or None
    canonical_uid, user_row = resolve_canonical_user(cand_id, x_user_id, cand_email)
    if user_row or cand_id or cand_email:
        return canonical_uid
    return "guest-copilot"


def _populate_verified_identity(effective_user_id: str, context: Dict[str, Any]) -> None:
    """Đối chiếu user_id qua auth-service HTTP-first (fallback AUTH_DB khi được phép) để xác thực email/role thật."""
    try:
        if not effective_user_id or effective_user_id == "guest-copilot":
            return
        from .quanta_v3.executors.common import resolve_verified_user_profile

        prof = resolve_verified_user_profile(
            effective_user_id,
            str(context.get("userEmail") or ""),
            context,
        )
        if prof.get("user_id") and prof.get("email"):
            context["verifiedUserId"] = prof["user_id"]
        if prof.get("email"):
            context["verifiedUserEmail"] = str(prof["email"]).strip().lower()
            context["userEmail"] = context["verifiedUserEmail"]
        if prof.get("role"):
            context["verifiedUserRole"] = str(prof["role"]).strip().lower()
            context["userRole"] = context["verifiedUserRole"]
        if prof.get("university") and not context.get("universityName"):
            context["universityName"] = str(prof["university"]).strip()
        if prof.get("faculty") and not context.get("facultyName"):
            context["facultyName"] = str(prof["faculty"]).strip()
    except Exception as e:
        logger.debug(f"[AI-SERVICE] Identity lookup warning: {e}")


_UNTRUSTED_CLIENT_CTX_KEYS = frozenset({
    "_sim_llm",
    "_simPlan",
    "verifiedUserId",
    "verifiedUserEmail",
    "verifiedUserRole",
    "_authHeader",
    "authorization",
    "quotaSummary",
})


def _sanitize_untrusted_context(raw_ctx: Any) -> Dict[str, Any]:
    """Loại bỏ mọi khóa nhận diện/ủy quyền/quota do client gửi lên trước khi server tự xác thực."""
    ctx = dict(raw_ctx) if isinstance(raw_ctx, dict) else {}
    for k in list(ctx.keys()):
        if k in _UNTRUSTED_CLIENT_CTX_KEYS or k.lower() in ("authorization", "_authheader"):
            ctx.pop(k, None)
    return ctx


def _attach_quota_summary(context: Dict[str, Any], q_status: Any) -> None:
    """Chuẩn hóa trạng thái quota từ `enforce_token_quota` thành dict 4 khóa gọn nhẹ vào context."""
    if not isinstance(q_status, dict):
        return
    context["quotaSummary"] = {
        "planCode": str(q_status.get("planCode") or "free"),
        "remainingTokens": int(q_status.get("remainingTokens") or 0),
        "limitTokens": int(q_status.get("effectiveLimit") or q_status.get("limitTokens") or 0),
        "exhausted": bool(q_status.get("isOverQuota")),
    }


def _get_user_memory_dict(db: Session, effective_user_id: str) -> Dict[str, Any]:
    return get_user_memory_dict(db, effective_user_id)


def _learn_from_interaction(
    db: Session,
    effective_user_id: str,
    message: str,
    context: Dict[str, Any],
    actions: Optional[List[Dict[str, Any]]] = None,
) -> None:
    learn_from_interaction(db, effective_user_id, message, context, actions)


def _compact_attachments(attachments: Optional[List[Dict[str, Any]]]) -> Optional[List[Dict[str, Any]]]:
    """Fix #3: Lưu ảnh/tệp xuống ổ đĩa (data/chat_uploads/) và giữ URL bền vững thay vì strip base64."""
    return persist_chat_attachments(attachments)


def load_recent_chat_attachments(
    db: Session,
    effective_user_id: str,
    limit_turns: int = 6,
    max_age_minutes: int = 30,
) -> Optional[List[Dict[str, Any]]]:
    """Đọc trực tiếp ảnh/tệp gần nhất từ CopilotChatMessageDB (không phụ thuộc history fallback của FE)."""
    try:
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=max_age_minutes)
        rows = (
            db.query(CopilotChatMessageDB)
            .filter(
                CopilotChatMessageDB.user_id == effective_user_id,
                CopilotChatMessageDB.role == "user",
                CopilotChatMessageDB.created_at >= cutoff,
            )
            .order_by(CopilotChatMessageDB.created_at.desc())
            .limit(max(1, limit_turns))
            .all()
        )
        for row in rows:
            atts = getattr(row, "attachments", None)
            if isinstance(atts, list) and atts:
                valid = [a for a in atts if isinstance(a, dict) and (a.get("url") or a.get("data") or a.get("textContent"))]
                if valid:
                    return valid
    except Exception as exc:
        logger.debug("[AI-SERVICE] load_recent_chat_attachments skipped: %s", exc)
    return None


def _save_chat_turn(
    db: Session,
    effective_user_id: str,
    message: str,
    attachments: Optional[List[Dict[str, Any]]],
    reply: str,
    actions: Optional[List[Dict[str, Any]]],
    suggested_actions: Optional[List[str]],
    rag_sources: Optional[List[Dict[str, Any]]],
    context: Dict[str, Any],
    trace_id: Optional[str] = None,
) -> None:
    try:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        stored_msg = message or "(Đã gửi tệp đính kèm)"
        is_recovery_msg = stored_msg.startswith("[QUANTA_INCIDENT_RECOVERY]")
        if not is_recovery_msg:
            u_msg = CopilotChatMessageDB(
                id=f"usr-{uuid4().hex[:12]}",
                user_id=effective_user_id,
                role="user",
                content=stored_msg,
                attachments=_compact_attachments(attachments),
                screen=context.get("currentScreen"),
                document_id=context.get("documentId") or context.get("document_id"),
                created_at=now,
            )
            db.add(u_msg)
        b_msg = CopilotChatMessageDB(
            id=f"bot-{uuid4().hex[:12]}",
            user_id=effective_user_id,
            role="assistant",
            content=reply,
            actions=actions or [],
            suggested_actions=suggested_actions or [],
            rag_sources=rag_sources or [],
            screen=context.get("currentScreen"),
            document_id=context.get("documentId") or context.get("document_id"),
            trace_id=trace_id,
            created_at=now + timedelta(milliseconds=1),
        )
        db.add(b_msg)
        db.commit()
    except Exception as save_err:
        db.rollback()
        print(f"[AI-SERVICE] Warning saving chat turn: {save_err}")


def _load_recent_chat_attachments_in_thread(effective_user_id: str) -> List[Dict[str, Any]]:
    r_db = SessionLocal()
    try:
        return load_recent_chat_attachments(r_db, effective_user_id, limit_turns=6, max_age_minutes=30)
    finally:
        r_db.close()


async def _attach_recent_chat_attachments_async(
    context: Dict[str, Any],
    effective_user_id: str,
    history: List[Dict[str, Any]],
) -> None:
    recent_atts = await asyncio.to_thread(_load_recent_chat_attachments_in_thread, effective_user_id)
    if recent_atts:
        context["_chatAttachments"] = recent_atts
    elif history:
        for h_item in reversed(history[-6:]):
            if isinstance(h_item, dict) and isinstance(h_item.get("attachments"), list) and h_item.get("attachments"):
                context["_chatAttachments"] = h_item["attachments"]
                break


@app.post("/chat")
@app.post("/ai/chat")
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
    is_sim_llm = _is_sim_llm_request(request)
    if is_sim_llm:
        context["_sim_llm"] = True
        if isinstance(raw_ctx, dict) and isinstance(raw_ctx.get("_simPlan"), dict):
            context["_simPlan"] = raw_ctx["_simPlan"]
    else:
        context.pop("_simPlan", None)

    effective_user_id = _resolve_chat_user_id(user_id, x_user_email, context, x_user_id)
    if not is_sim_llm:
        _attach_quota_summary(context, enforce_token_quota(effective_user_id, x_user_email or context.get("userEmail")))
    context["userId"] = effective_user_id
    auth_hdr = (request.headers.get("authorization") or "").strip()
    if auth_hdr:
        context["authorization"] = auth_hdr
    _populate_verified_identity(effective_user_id, context)
    history = load_authoritative_recent_history(db, effective_user_id, history, limit=12)

    academic_memory = _get_user_memory_dict(db, effective_user_id)
    persisted_att: Optional[List[Dict[str, Any]]] = None
    if attachments:
        persisted_att = await asyncio.to_thread(persist_chat_attachments, attachments)
        if persisted_att:
            context["_chatAttachments"] = persisted_att
    else:
        await _attach_recent_chat_attachments_async(context, effective_user_id, history)
    try:
        result = await generator.chat_with_copilot(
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
    _save_chat_turn(db, effective_user_id, message, persisted_att or attachments, reply_text, actions, suggestions, rag_sources, context, trace_id=assigned_trace_id)
    _learn_from_interaction(db, effective_user_id, message, context, actions)
    _spawn_background_task(update_rolling_conversation_summary(effective_user_id, generator, skip_llm=is_sim_llm))
    trace_id = record_observatory_turn(
        db,
        user_id=effective_user_id,
        user_email=str(x_user_email or context.get("userEmail") or ""),
        message=message,
        context=context,
        final_event=result,
        trace_id=assigned_trace_id,
    )
    if not is_sim_llm:
        record_ai_token_usage(
            db=db,
            user_id=effective_user_id,
            operation="copilot_chat",
            model_name=str(usage.get("model") or getattr(generator, "model_name", "gemini-2.5-flash")),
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


@app.post("/chat/stream")
@app.post("/ai/chat/stream")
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
    is_sim_llm = _is_sim_llm_request(request)
    if is_sim_llm:
        context["_sim_llm"] = True
        if isinstance(raw_ctx, dict) and isinstance(raw_ctx.get("_simPlan"), dict):
            context["_simPlan"] = raw_ctx["_simPlan"]
    else:
        context.pop("_simPlan", None)

    def _prepare_stream_state_sync():
        eff_uid = _resolve_chat_user_id(user_id, x_user_email, context, x_user_id)
        if not is_sim_llm:
            _attach_quota_summary(context, enforce_token_quota(eff_uid, x_user_email or context.get("userEmail")))
        context["userId"] = eff_uid
        auth_hdr = (request.headers.get("authorization") or "").strip()
        if auth_hdr:
            context["authorization"] = auth_hdr
        _populate_verified_identity(eff_uid, context)
        read_db = SessionLocal()
        try:
            loaded_hist = load_authoritative_recent_history(read_db, eff_uid, history, limit=12)
            acad_mem = _get_user_memory_dict(read_db, eff_uid)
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
            async for ev in generator.chat_with_copilot_stream(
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
                            _save_chat_turn(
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
                            _learn_from_interaction(
                                save_db,
                                effective_user_id,
                                message,
                                context,
                                actions_list,
                            )
                            record_observatory_turn(
                                save_db,
                                user_id=effective_user_id,
                                user_email=str(x_user_email or context.get("userEmail") or ""),
                                message=message,
                                context=context,
                                final_event=final_event,
                                trace_id=assigned_trace_id,
                            )
                            if not is_sim_llm:
                                record_ai_token_usage(
                                    db=save_db,
                                    user_id=effective_user_id,
                                    operation="copilot_stream",
                                    model_name=str(usage.get("model") or getattr(generator, "model_name", "gemini-2.5-flash")),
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
                    _spawn_background_task(
                        update_rolling_conversation_summary(effective_user_id, generator, skip_llm=is_sim_llm)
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


@app.get("/chat/history")
@app.get("/ai/chat/history")
def get_copilot_chat_history(
    limit: int = 100,
    before: Optional[str] = None,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Lấy lịch sử hội thoại Quanta đã đồng bộ trên CSDL backend (hỗ trợ phân trang theo mốc createdAt)."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    cap = min(max(1, limit), 200)
    query = db.query(CopilotChatMessageDB).filter(CopilotChatMessageDB.user_id == effective_user_id)
    if before:
        try:
            clean_before = before.strip().replace("Z", "+00:00")
            before_dt = datetime.fromisoformat(clean_before)
            if before_dt.tzinfo is not None:
                before_dt = before_dt.astimezone(timezone.utc).replace(tzinfo=None)
            query = query.filter(CopilotChatMessageDB.created_at < before_dt)
        except Exception:
            pass
    raw_rows = (
        query.order_by(CopilotChatMessageDB.created_at.desc())
        .limit(cap + 1)
        .all()
    )
    has_more = len(raw_rows) > cap
    rows = raw_rows[:cap]
    rows.reverse()
    def _format_created_at(dt: Optional[datetime]) -> tuple[str, Optional[str]]:
        if not dt:
            return "", None
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        vn_dt = utc_dt.astimezone(VN_TZ)
        iso_str = utc_dt.replace(tzinfo=None).isoformat() + "Z"
        return vn_dt.strftime("%H:%M"), iso_str

    candidate_trace_ids: List[str] = []
    for r in rows:
        if r.role == "assistant":
            if getattr(r, "trace_id", None):
                candidate_trace_ids.append(str(r.trace_id))
            candidate_trace_ids.append(f"hist-{r.id}"[:80])

    trace_meta: Dict[str, str] = {}
    if candidate_trace_ids:
        try:
            from .models import QuantaTurnTraceDB
            trace_rows = (
                db.query(QuantaTurnTraceDB.id, QuantaTurnTraceDB.user_feedback)
                .filter(QuantaTurnTraceDB.id.in_(list(set(candidate_trace_ids))))
                .all()
            )
            trace_meta = {str(t_id): str(t_fb or "") for t_id, t_fb in trace_rows}
        except Exception:
            trace_meta = {}

    formatted_messages = []
    for r in rows:
        ts, created_at_iso = _format_created_at(r.created_at)
        item_payload: Dict[str, Any] = {
            "id": r.id,
            "role": r.role,
            "content": verify_and_sanitize_reply(r.content, r.actions or [], "") if r.role == "assistant" else r.content,
            "attachments": r.attachments or [],
            "actions": r.actions or [],
            "suggestedActions": r.suggested_actions or [],
            "ragSources": r.rag_sources or [],
            "timestamp": ts,
            "createdAt": created_at_iso,
        }
        if r.role == "assistant":
            direct_tid = str(getattr(r, "trace_id", "") or "").strip()
            hist_tid = f"hist-{r.id}"[:80]
            resolved_tid = direct_tid if direct_tid else (hist_tid if hist_tid in trace_meta else "")
            if resolved_tid:
                item_payload["traceId"] = resolved_tid
                fb_val = trace_meta.get(resolved_tid, "")
                if fb_val in ("up", "down"):
                    item_payload["userFeedback"] = fb_val
        formatted_messages.append(item_payload)

    return {
        "success": True,
        "userId": effective_user_id,
        "hasMore": has_more,
        "messages": formatted_messages,
    }


@app.delete("/chat/history")
@app.delete("/ai/chat/history")
def clear_copilot_chat_history(
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Xóa lịch sử hội thoại Quanta của người dùng trên CSDL backend."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    deleted = (
        db.query(CopilotChatMessageDB)
        .filter(CopilotChatMessageDB.user_id == effective_user_id)
        .delete()
    )
    db.commit()
    reset_conversation_summary(db, effective_user_id)
    return {"success": True, "deleted": deleted}


@app.get("/chat/memory")
@app.get("/ai/chat/memory")
def get_copilot_memory(
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Xem hồ sơ trí nhớ học thuật động của giảng viên."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    return {"success": True, "memory": _get_user_memory_dict(db, effective_user_id)}


@app.put("/chat/memory")
@app.put("/ai/chat/memory")
def update_copilot_memory(
    req: Dict[str, Any],
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Cập nhật hoặc bổ sung ghi chú/gu ra đề cho hồ sơ trí nhớ học thuật."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    mem = db.query(UserAcademicMemoryDB).filter(UserAcademicMemoryDB.user_id == effective_user_id).first()
    if not mem:
        mem = UserAcademicMemoryDB(user_id=effective_user_id, subject_areas=[], recent_edits=[], custom_notes=[])
        db.add(mem)
    if "subject_areas" in req and isinstance(req["subject_areas"], list):
        mem.subject_areas = req["subject_areas"][:15]
    if "preferred_bloom_ratio" in req:
        mem.preferred_bloom_ratio = req["preferred_bloom_ratio"]
    if "preferred_difficulty" in req:
        mem.preferred_difficulty = req["preferred_difficulty"]
    if "pedagogical_style" in req:
        mem.pedagogical_style = req["pedagogical_style"]
    if "custom_notes" in req and isinstance(req["custom_notes"], list):
        mem.custom_notes = req["custom_notes"][:20]
    mem.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return {"success": True, "memory": _get_user_memory_dict(db, effective_user_id)}


@app.delete("/chat/memory")
@app.delete("/ai/chat/memory")
def reset_copilot_memory(
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Đặt lại hồ sơ trí nhớ học thuật về mặc định."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    db.query(UserAcademicMemoryDB).filter(UserAcademicMemoryDB.user_id == effective_user_id).delete()
    db.commit()
    return {"success": True}


def _resolve_safe_chat_file(base_dir: str, filename: str, not_found_detail: str) -> tuple[str, str]:
    """Validate and resolve filename strictly inside base_dir to prevent path traversal."""
    safe_name = os.path.basename(filename or "")
    if not safe_name or not re.fullmatch(r"[A-Za-z0-9._-]+", safe_name) or ".." in safe_name:
        raise HTTPException(status_code=400, detail="Tên tệp không hợp lệ.")
    real_base = os.path.realpath(base_dir)
    real_target = os.path.realpath(os.path.join(real_base, safe_name))
    if os.path.commonpath([real_base, real_target]) != real_base or not os.path.isfile(real_target):
        raise HTTPException(status_code=404, detail=not_found_detail)
    return safe_name, real_target


@app.get("/chat/uploads/{filename}")
@app.get("/ai/chat/uploads/{filename}")
def serve_copilot_chat_upload(filename: str):
    """Fix #3: Phục vụ ảnh/tệp đính kèm chat bền vững qua URL."""
    _, file_path = _resolve_safe_chat_file(CHAT_UPLOADS_DIR, filename, "Tệp đính kèm không tồn tại.")
    return FileResponse(file_path)


@app.get("/chat/exports/{filename}")
@app.get("/ai/chat/exports/{filename}")
def serve_copilot_chat_export(filename: str):
    """Fix #5: Tải xuống file đề thi (.docx, .pdf, .zip) do Quanta tạo với đúng Content-Type."""
    safe_name, file_path = _resolve_safe_chat_file(CHAT_EXPORTS_DIR, filename, "File xuất đề thi không tồn tại.")
    ext = os.path.splitext(safe_name)[1].lower()
    if ext == ".pdf":
        mime = "application/pdf"
    elif ext == ".zip":
        mime = "application/zip"
    else:
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return FileResponse(
        file_path,
        media_type=mime,
        filename=safe_name,
    )


@app.post("/chat/export-docx")
@app.post("/ai/chat/export-docx")
def export_copilot_questions_docx(req: Dict[str, Any]):
    """Fix #5: Xuất trực tiếp danh sách câu hỏi từ Quanta Copilot ra file .docx."""
    questions = req.get("questions") or []
    if not isinstance(questions, list) or len(questions) == 0:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi trống.")
    title = str(req.get("title") or "Đề Thi Quanta Copilot")
    raw_bytes, filename = build_questions_docx_bytes(title, questions)
    return Response(
        content=raw_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/chat/feedback")
@app.post("/ai/chat/feedback")
def submit_copilot_feedback(
    req: Dict[str, Any],
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Lưu phản hồi 👍 / 👎 trực tiếp từ người dùng vào bảng Telemetry Quanta."""
    trace_id = str(req.get("traceId") or req.get("trace_id") or "").strip()
    vote = str(req.get("vote") or "").strip().lower()
    reason = str(req.get("reason") or "").strip()
    if not trace_id:
        raise HTTPException(status_code=400, detail="Thiếu traceId")
    effective_uid = _resolve_chat_user_id(user_id, x_user_email, req, x_user_id)
    try:
        res = record_user_feedback(db, effective_uid, trace_id, vote, reason)
        return {"status": "success", **res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))


@app.get("/observatory/overview")
@app.get("/ai/observatory/overview")
def observatory_overview_endpoint(
    days: int = Query(default=14, ge=1, le=90),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {"status": "success", **get_observatory_overview(db, days=days)}


@app.get("/observatory/traces")
@app.get("/ai/observatory/traces")
def observatory_traces_endpoint(
    verdict: Optional[str] = Query(default=None),
    domain: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    user_email: Optional[str] = Query(default=None),
    days: Optional[int] = Query(default=None, ge=1, le=365),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    feedback: Optional[str] = Query(default=None),
    fail_category: Optional[str] = Query(default=None),
    incident_only: Optional[bool] = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {
        "status": "success",
        **list_observatory_traces(
            db,
            verdict=verdict,
            domain=domain,
            status=status_filter,
            search=search,
            user_email=user_email,
            days=days,
            date_from=date_from,
            date_to=date_to,
            feedback=feedback,
            fail_category=fail_category,
            incident_only=incident_only,
            limit=limit,
            offset=offset,
        ),
    }


@app.get("/observatory/traces/export")
@app.get("/ai/observatory/traces/export")
def observatory_traces_export_endpoint(
    format: str = Query(default="jsonl"),
    verdict: Optional[str] = Query(default=None),
    domain: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    user_email: Optional[str] = Query(default=None),
    days: Optional[int] = Query(default=None, ge=1, le=365),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    feedback: Optional[str] = Query(default=None),
    fail_category: Optional[str] = Query(default=None),
    incident_only: Optional[bool] = Query(default=None),
    limit: int = Query(default=1000, ge=1, le=1000),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    trace_res = list_observatory_traces(
        db,
        verdict=verdict,
        domain=domain,
        status=status_filter,
        search=search,
        user_email=user_email,
        days=days,
        date_from=date_from,
        date_to=date_to,
        feedback=feedback,
        fail_category=fail_category,
        incident_only=incident_only,
        limit=limit,
        offset=0,
        max_limit=1000,
    )
    body, media_type, ext = build_traces_export_payload(
        trace_res,
        fmt=format,
        filters={
            "verdict": verdict,
            "domain": domain,
            "status": status_filter,
            "search": search,
            "user_email": user_email,
            "days": days,
            "date_from": date_from,
            "date_to": date_to,
            "feedback": feedback,
            "fail_category": fail_category,
            "incident_only": incident_only,
        },
    )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="quanta_traces_{stamp}.{ext}"'},
    )


@app.get("/observatory/episodes")
@app.get("/ai/observatory/episodes")
def observatory_episodes_endpoint(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    domain: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {
        "status": "success",
        **list_observatory_episodes(db, status=status_filter, domain=domain, search=search, limit=limit, offset=offset),
    }


@app.get("/observatory/episodes/export")
@app.get("/ai/observatory/episodes/export")
def observatory_episodes_export_endpoint(
    status_filter: Optional[str] = Query(default="ACTIVE", alias="status"),
    domain: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    body = export_observatory_episodes_jsonl(db, status=status_filter, domain=domain, search=search)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return Response(
        content=body,
        media_type="application/x-ndjson; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="quanta_episodes_{stamp}.jsonl"'},
    )


@app.post("/observatory/episodes/{episode_id}/revoke")
@app.post("/ai/observatory/episodes/{episode_id}/revoke")
def observatory_episode_revoke_endpoint(
    episode_id: str,
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    try:
        return {"status": "success", "episode": set_episode_status(db, episode_id, "REVOKED")}
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))


@app.post("/observatory/episodes/{episode_id}/restore")
@app.post("/ai/observatory/episodes/{episode_id}/restore")
def observatory_episode_restore_endpoint(
    episode_id: str,
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    try:
        return {"status": "success", "episode": set_episode_status(db, episode_id, "ACTIVE")}
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))


@app.post("/observatory/traces/{trace_id}/freeze")
@app.post("/ai/observatory/traces/{trace_id}/freeze")
def observatory_freeze_trace_endpoint(
    trace_id: str,
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    try:
        return {"status": "success", **freeze_trace_to_gate(db, trace_id)}
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))


@app.post("/observatory/traces/{trace_id}/resolve")
@app.post("/ai/observatory/traces/{trace_id}/resolve")
def observatory_resolve_trace_endpoint(
    trace_id: str,
    req: Optional[Dict[str, Any]] = None,
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    body = req or {}
    try:
        updated = resolve_trace(
            db,
            trace_id=trace_id,
            resolution_status=str(body.get("resolutionStatus") or "FIXED"),
            fixed_version=str(body.get("fixedVersion") or ""),
        )
        return {"status": "success", "trace": updated}
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@app.get("/observatory/gate")
@app.get("/ai/observatory/gate")
def observatory_gate_endpoint(
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {"status": "success", "gate": get_release_gate_report(db)}


@app.get("/observatory/evolution")
@app.get("/ai/observatory/evolution")
def observatory_evolution_list_endpoint(
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {"status": "success", "releases": get_evolution_history(db)}


@app.post("/observatory/evolution")
@app.post("/ai/observatory/evolution")
def observatory_evolution_upsert_endpoint(
    req: Dict[str, Any],
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    try:
        rel = upsert_evolution_release(db, req)
        return {"status": "success", "release": rel}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@app.get("/quanta/engine-info")
@app.get("/ai/quanta/engine-info")
def quanta_engine_info_endpoint():
    """Trả về thông tin Quanta v3.0 Engine và danh sách công cụ khả dụng."""
    from .quanta_v3 import QUANTA_VERSION, V3_TOOLS

    return {
        "engine": "v3",
        "version": QUANTA_VERSION,
        "composableToolsCount": len(V3_TOOLS),
        "flowTemplates": [],
    }
