# -*- coding: utf-8 -*-
"""Zero-downtime RAG swap and post-worker moderation."""
from __future__ import annotations
import hashlib, io, json, logging, os, secrets, shutil, sys, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4
import httpx
from fastapi import APIRouter, Body, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
try:
    from ..abuse_guard import record_violation_and_enforce
    from ..auth import get_current_user_id, get_optional_user_info
    from ..bundle_builder import apply_worker_patch_to_slots, cleanup_worker_artifacts
    from ..cache import cache
    from ..chunker import TextChunker
    from ..database import get_db
    from ..font_engine import UniversalFontEngine
    from ..models import (BlockedDocumentHashDB, DocumentChapterDB, DocumentChunkDB, DocumentDB,
                          WorkerNodeDB, WorkerTokenDB, WorkerUpgradeJobDB)
    from ..moderation_evidence import build_moderation_evidence
    from ..nsfw_guard import screen_raw_image_blobs
    from ..policy_config import get_moderation_policy
    from ..pre_screener import screen_document_stratified
    from ..storage_helpers import EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from ..text_fingerprint import build_text_fingerprint
except ImportError:
    from abuse_guard import record_violation_and_enforce
    from auth import get_current_user_id, get_optional_user_info
    from bundle_builder import apply_worker_patch_to_slots, cleanup_worker_artifacts
    from cache import cache
    from chunker import TextChunker
    from database import get_db
    from font_engine import UniversalFontEngine
    from models import (BlockedDocumentHashDB, DocumentChapterDB, DocumentChunkDB, DocumentDB,
                        WorkerNodeDB, WorkerTokenDB, WorkerUpgradeJobDB)
    from moderation_evidence import build_moderation_evidence
    from nsfw_guard import screen_raw_image_blobs
    from policy_config import get_moderation_policy
    from pre_screener import screen_document_stratified
    from storage_helpers import EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from text_fingerprint import build_text_fingerprint
logger = logging.getLogger("document-service.worker_queue")
from .worker_queue_helpers import (
    CreateWorkerTokenRequest, LEASE_DURATION_SECONDS, NODE_OFFLINE_SECONDS, RAG_SERVICE_URL,
    StaleWorkerSubmitError, WORKER_KIT_SCRIPT_PATH, _STAGE_LABELS_VI, _build_rag_headers,
    _check_fresh_job_and_doc_validity, _delete_extracted_images, _format_worker_stage_vi,
    _get_worker_policy, _hash_token, _promote_healthy_sibling, _reclaim_expired_leases,
    _require_admin, _utc_now, _verify_worker_token, cancel_worker_jobs_for_document,
    enqueue_worker_upgrade_job,
)
_WQ_FACADE_MOD = None


def _wq_mod():
    if _WQ_FACADE_MOD is not None:
        return _WQ_FACADE_MOD
    pkg = __package__
    if pkg and f"{pkg}.worker_queue" in sys.modules:
        return sys.modules[f"{pkg}.worker_queue"]
    if "worker_queue" in sys.modules:
        return sys.modules["worker_queue"]
    from . import worker_queue as _wq
    return _wq

def _atomic_zero_downtime_swap_and_moderate(
    db: Session,
    job: WorkerUpgradeJobDB,
    doc: DocumentDB,
    slot_results: Dict[str, Dict[str, Any]],
    cropped_figures_map: Dict[str, bytes],
    audit_images_map: Optional[Dict[str, bytes]] = None,
) -> Dict[str, Any]:
    """
    Ghép kết quả Worker vào đúng `[[MEDIA_SLOT:...]]`, hậu kiểm duyệt (thu hồi ngay nếu vi phạm),
    hoặc Upsert RAG mới -> Prune RAG cũ -> Atomic Swap PostgreSQL Transaction.
    """
    now = _utc_now()
    stale_reason = _check_fresh_job_and_doc_validity(
        db=db,
        job_id=job.id,
        worker_id=str(job.worker_id or ""),
        lease_token=str(job.lease_token or ""),
        doc_id=doc.id,
        run_id=job.run_id,
        now=now,
    )
    if stale_reason:
        raise StaleWorkerSubmitError(f"Job/document stale before patch: {stale_reason}")

    merged_pages = apply_worker_patch_to_slots(
        document_id=doc.id,
        run_id=job.run_id,
        slot_results=slot_results,
        cropped_figures_map=cropped_figures_map,
    )
    if not merged_pages:
        raise ValueError("Không đọc được bản lưu đệm vị trí `raw_pages_slots.json` hoặc sai phiên bản runId.")

    page_texts = [str(p.get("text") or "") for p in merged_pages]
    full_text = "\n".join(page_texts).strip()
    if len(full_text) < 20:
        raise ValueError("Nội dung sau nâng cấp Worker quá ngắn.")

    # BẮT BUỘC: Hậu kiểm duyệt đầy đủ cả CHỮ (Tesseract/PaddleOCR) lẫn ẢNH (`cropped_figures_map`) từ Worker
    try:
        mod_pol = get_moderation_policy()
        ai_mod_enabled = bool(mod_pol.get("ai_moderation_enabled", True))
        nsfw_mod_enabled = bool(mod_pol.get("nsfw_guard_enabled", True))
    except Exception:
        ai_mod_enabled = True
        nsfw_mod_enabled = True
    screen_res = _wq_mod().screen_document_stratified(
        b"",
        ext=Path(doc.name or "doc.pdf").suffix.lstrip(".").lower() or "pdf",
        filename=doc.name or "document",
        current_author=None,
        skip_ai=not ai_mod_enabled,
        parsed_pages_override=page_texts,
    )
    nsfw_scan_map = audit_images_map if audit_images_map else cropped_figures_map
    if screen_res.get("passed", True) and nsfw_mod_enabled and nsfw_scan_map:
        img_screen_res = _wq_mod().screen_raw_image_blobs(
            nsfw_scan_map,
            filename=doc.name or "document",
            skip_ai=not ai_mod_enabled,
        )
        if not img_screen_res.get("passed", True):
            screen_res = img_screen_res
    if not screen_res.get("passed", True):
        # Kiểm tra lại trạng thái mới nhất trước khi commit thu hồi
        stale_before_revoke = _check_fresh_job_and_doc_validity(
            db=db,
            job_id=job.id,
            worker_id=str(job.worker_id or ""),
            lease_token=str(job.lease_token or ""),
            doc_id=doc.id,
            run_id=job.run_id,
            now=_utc_now(),
        )
        if stale_before_revoke:
            raise StaleWorkerSubmitError(f"Job/document stale before moderation revoke: {stale_before_revoke}")

        base_reason = screen_res.get("moderation_reason") or "Phát hiện nội dung vi phạm sau khi Worker bóc tách sâu."
        mod_cat = screen_res.get("moderation_category") or "unrelated_junk"
        warning_suffix = ""
        if not bool(screen_res.get("skip_strike")):
            try:
                enf = record_violation_and_enforce(
                    db=db,
                    cache_client=cache,
                    user_id=doc.user_id,
                    user_email=None,
                    role="lecturer",
                    document_id=doc.id,
                    filename=doc.name or doc.id,
                    violation_type=mod_cat,
                    severity=screen_res.get("severity") or "high",
                    detail=base_reason,
                )
                if isinstance(enf, dict) and enf.get("warningMessage"):
                    warning_suffix = f"\n{enf['warningMessage']}"
            except Exception as enf_err:
                logger.warning("[WorkerModeration] record_violation_and_enforce failed for %s: %s", doc.id, enf_err)

        full_rej_msg = f"{base_reason}{warning_suffix}"
        now_rev = _utc_now()
        # Thu hồi ngay lập tức — kể cả khi giáo trình đã chia sẻ lên Thư viện công khai!
        doc.is_shared = 0
        doc.sharing_scope = "private"
        doc.is_approved = 0
        doc.is_active_version = 0
        doc.status = "quarantined"
        doc.progress = 0
        doc.worker_status = "revoked"
        doc.moderation_status = "quarantined"
        doc.moderation_category = mod_cat
        doc.moderation_confidence = int(screen_res.get("moderation_confidence") or 88)
        doc.moderation_reason = full_rej_msg
        ev_payload = screen_res.get("moderation_evidence")
        if not isinstance(ev_payload, dict) or not isinstance(ev_payload.get("items"), list):
            ev_payload = build_moderation_evidence(
                {"total_pages": len(merged_pages)},
                {**screen_res, "moderation_reason": full_rej_msg, "moderation_category": mod_cat},
            )
        else:
            ev_payload = dict(ev_payload)
            if not ev_payload.get("totalPages"):
                ev_payload["totalPages"] = len(merged_pages)
            if warning_suffix and not ev_payload.get("strikeNotice"):
                ev_payload["strikeNotice"] = warning_suffix.strip()[:300]
        doc.moderation_evidence_json = json.dumps(ev_payload, ensure_ascii=False)
        doc.error_message = full_rej_msg
        doc.updated_at = now_rev

        _promote_healthy_sibling(db, doc, now_rev)

        raw_fp = str(doc.file_path or "").strip()
        norm_fp = raw_fp.replace("\\", "/")
        src_cand = Path(raw_fp) if raw_fp else None
        if src_cand is not None and not src_cand.exists():
            alt_norm = Path(norm_fp)
            if alt_norm.exists():
                src_cand = alt_norm
            else:
                alt_cand = STORAGE_DIR / Path(norm_fp).name
                src_cand = alt_cand if alt_cand.exists() else None
        if src_cand is not None and src_cand.exists():
            try:
                QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
                dest_name = src_cand.name if src_cand.name.startswith(f"{doc.id}_") else f"{doc.id}_{src_cand.name}"
                q_dest = QUARANTINE_DIR / dest_name
                if src_cand.resolve() != q_dest.resolve():
                    shutil.move(str(src_cand), str(q_dest))
                    doc.quarantine_path = str(q_dest)
                    doc.file_path = str(q_dest)
            except Exception as mv_err:
                logger.warning("[WorkerModeration] Quarantine move warning for %s: %s", doc.id, mv_err)

        text_fp = build_text_fingerprint(full_text)
        if doc.file_hash:
            existing_bh = db.execute(select(BlockedDocumentHashDB).filter_by(file_hash=doc.file_hash)).scalar_one_or_none()
            if not existing_bh:
                db.add(
                    BlockedDocumentHashDB(
                        file_hash=doc.file_hash,
                        filename=doc.name,
                        category=doc.moderation_category or "unrelated_junk",
                        reason=doc.moderation_reason,
                        blocked_by="worker_post_ocr_gate",
                        text_simhash=text_fp.get("simhash") or None,
                        text_shingles=text_fp.get("shingles") or None,
                        created_at=now_rev,
                    )
                )

        db.query(DocumentChunkDB).filter_by(document_id=doc.id).delete()
        db.query(DocumentChapterDB).filter_by(document_id=doc.id).delete()
        job.status = "completed"
        job.stage = "revoked_on_worker_moderation"
        job.progress = 100
        job.completed_at = now_rev
        job.updated_at = now_rev
        db.commit()

        _delete_extracted_images(doc.id)
        try:
            cache.clear_document_cache(doc.id)
            with _wq_mod().httpx.Client(timeout=15.0) as client:
                client.delete(
                    f"{RAG_SERVICE_URL}/vectors/document/{doc.id}",
                    headers=_build_rag_headers(doc.user_id),
                )
        except Exception as clean_err:
            logger.warning("[WorkerModeration] RAG/cache cleanup warning for %s: %s", doc.id, clean_err)
        cleanup_worker_artifacts(doc.id, job.bundle_path)
        return {"action": "revoked", "reason": doc.moderation_reason}

    # Cắt lại chunk theo cấu trúc trang & hình mới (mã chunk mang hậu tố -w{attempts} để upsert không đè chéo)
    chunks, chapters_metadata = TextChunker.chunk_by_semantic_blocks(merged_pages, doc.id)
    ver_suffix = f"w{int(job.attempts or 1)}_{uuid4().hex[:4]}"
    page_imgs_lookup = {int(p.get("page_number") or idx + 1): list(p.get("images") or []) for idx, p in enumerate(merged_pages)}

    prepared_chunks: List[Dict[str, Any]] = []
    for idx_c, c in enumerate(chunks):
        new_cid = f"{doc.id}_{ver_suffix}_c{idx_c + 1:04d}"
        c_text = UniversalFontEngine.sanitize_control_chars(str(c.get("text") or ""))
        p_num = int(c.get("page_number") or 1)
        prepared_chunks.append({
            "chunk_id": new_cid,
            "document_id": doc.id,
            "page_number": p_num,
            "chapter": UniversalFontEngine.sanitize_control_chars(str(c.get("chapter") or "Nội dung chung")),
            "text": c_text,
            "char_count": len(c_text),
            "images": [],
            "associated_images": [],
        })
    TextChunker.assign_images_to_chunks(prepared_chunks, page_imgs_lookup)

    old_chunk_ids = [
        str(r[0]) for r in db.query(DocumentChunkDB.id).filter_by(document_id=doc.id).all() if r and r[0]
    ]

    # Zero-Downtime RAG Swap:
    # 1) Upsert toàn bộ chunks mới (silent_reindex=True, replace_existing=False) — CHƯA xóa vector cũ!
    headers = _build_rag_headers(doc.user_id)
    keep_ids = [c["chunk_id"] for c in prepared_chunks]
    rag_ok, rag_err_msg, rag_batch_size = False, "", 180
    try:
        with _wq_mod().httpx.Client(timeout=300.0) as client:
            rag_ok = True
            for b_start in range(0, len(prepared_chunks), rag_batch_size):
                resp = client.post(
                    f"{RAG_SERVICE_URL}/index-chunks",
                    headers=headers,
                    json={"document_id": doc.id, "chunks": prepared_chunks[b_start:b_start + rag_batch_size],
                          "chunk_offset": b_start, "replace_existing": False, "silent_reindex": True},
                )
                if resp.status_code != 200:
                    rag_ok = False
                    rag_err_msg = f"/index-chunks HTTP {resp.status_code}: {resp.text[:240]}"
                    break
    except Exception as rag_err:
        rag_err_msg = str(rag_err)
        logger.warning("[WorkerSwap] RAG silent reindex error for %s: %s", doc.id, rag_err)
        rag_ok = False

    def _best_effort_prune(ids: List[str], label: str) -> None:
        try:
            with _wq_mod().httpx.Client(timeout=30.0) as client:
                pr = client.post(f"{RAG_SERVICE_URL}/vectors/document/{doc.id}/prune-except", headers=headers, json={"keep_ids": ids})
                if getattr(pr, "status_code", 200) != 200:
                    logger.warning("[WorkerSwap] %s prune HTTP %s for %s", label, pr.status_code, doc.id)
        except Exception as pe:
            logger.warning("[WorkerSwap] %s prune warning for %s: %s", label, doc.id, pe)

    if not rag_ok:
        if old_chunk_ids:
            _best_effort_prune(old_chunk_ids, "rollback")
        raise RuntimeError(f"RAG swap thất bại ({rag_err_msg or 'unknown'}), hủy commit để tránh trùng lặp vector.")

    stale_before_commit = _check_fresh_job_and_doc_validity(
        db=db, job_id=job.id, worker_id=str(job.worker_id or ""), lease_token=str(job.lease_token or ""),
        doc_id=doc.id, run_id=job.run_id, now=_utc_now(),
    )
    if stale_before_commit:
        if old_chunk_ids and not stale_before_commit.startswith("active_run_id_mismatch"):
            _best_effort_prune(old_chunk_ids, "stale_rollback")
        raise StaleWorkerSubmitError(f"Job/document stale before DB chunk swap commit: {stale_before_commit}")

    text_fp = build_text_fingerprint(full_text)
    now_commit = _utc_now()
    # 2) Atomic PostgreSQL Transaction: thay ChapterDB & ChunkDB TRƯỚC khi prune vector cũ
    db.query(DocumentChunkDB).filter_by(document_id=doc.id).delete()
    db.query(DocumentChapterDB).filter_by(document_id=doc.id).delete()
    db.flush()
    db.add_all([
        DocumentChapterDB(
            id=f"ch-{doc.id}-{ver_suffix}-{ch['chapter_index']}", document_id=doc.id,
            chapter_index=ch["chapter_index"], page_start=ch["page_start"], page_end=ch["page_end"],
            title=UniversalFontEngine.sanitize_control_chars(str(ch["title"] or ""))[:250],
        ) for ch in chapters_metadata
    ])
    db.add_all([
        DocumentChunkDB(
            id=c["chunk_id"], document_id=doc.id, page_number=c["page_number"], chapter=c["chapter"][:250],
            char_count=c["char_count"], text_snippet=c["text"],
            images_json=json.dumps(c["images"]) if c["images"] else None,
        ) for c in prepared_chunks
    ])
    doc.total_pages = max(int(doc.total_pages or 0), len(merged_pages))
    doc.chapters_count = len(chapters_metadata)
    if text_fp.get("simhash"):
        doc.text_simhash = text_fp["simhash"]
    if text_fp.get("shingles"):
        doc.text_shingles = text_fp["shingles"]
    doc.worker_status, doc.updated_at = "completed", now_commit
    job.status, job.progress, job.stage = "completed", 100, "upgraded_ready"
    job.completed_at = job.updated_at = now_commit
    db.commit()
    # 3) DB đã commit bền vững -> mới dọn vector cũ (lỗi prune chỉ warn, không rollback DB)
    _best_effort_prune(keep_ids, "post_commit")

    try:
        cache.clear_document_cache(doc.id)
    except Exception as cache_err:
        logger.warning("[WorkerSwap] Cache clear warning for %s: %s", doc.id, cache_err)
    cleanup_worker_artifacts(doc.id, job.bundle_path)
    return {
        "action": "upgraded",
        "chunksCount": len(prepared_chunks),
        "chaptersCount": len(chapters_metadata),
        "ragUpdated": rag_ok,
        "workerStatus": doc.worker_status,
        "completedAt": now_commit.isoformat(),
    }
