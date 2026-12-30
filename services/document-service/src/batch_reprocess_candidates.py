# -*- coding: utf-8 -*-
"""Candidate collectors & lock/prepare helpers for batch reprocess."""

from __future__ import annotations

import logging
import sys
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

from .vietnamese_lexical_scorer import VietnameseLexicalScorer

logger = logging.getLogger("document-service.batch")

def _br():
    return sys.modules[f"{__package__}.batch_reprocess"]

_EXCLUDED_BATCH_STATUSES = {
    "uploading",
    "screening",
    "extracting",
    "embedding",
    "awaiting_ocr_confirm",
    "awaiting_lineage_confirm",
    "cancelled",
    "quarantined",
    "appealing",
    "rejected_final",
}



def get_document_reprocess_lock(doc_id: str) -> threading.RLock:
    """Trả về RLock riêng theo từng document_id để chống xung đột giữa batch và thao tác đơn lẻ."""
    key = str(doc_id or "").strip()
    with _br()._DOC_LOCKS_GUARD:
        lock = _br()._DOC_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _br()._DOC_LOCKS[key] = lock
        return lock


def prepare_single_document_reprocess(
    doc_id: str,
    db: Any,
    cache_client: Any,
) -> str:
    """Cấp active_run_id mới, xóa cờ hủy cũ và hủy job Worker cũ trước khi tái xử lý 1 tài liệu."""
    new_run_id = uuid.uuid4().hex[:12]
    if cache_client is not None:
        try:
            if hasattr(cache_client, "clear_cancel_flag"):
                cache_client.clear_cancel_flag(doc_id)
            if hasattr(cache_client, "set_active_run_id"):
                cache_client.set_active_run_id(doc_id, new_run_id)
        except Exception as exc:
            logger.warning("[BatchReprocess] Cache run setup warning for %s: %s", doc_id, exc)

    if db is not None and hasattr(db, "query"):
        try:
            from .models import DocumentDB, WorkerUpgradeJobDB
            from datetime import datetime, timezone

            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            doc = db.query(DocumentDB).filter_by(id=doc_id).first()
            if doc is not None:
                doc.active_run_id = new_run_id
                doc.updated_at = now_utc
            db.query(WorkerUpgradeJobDB).filter(
                WorkerUpgradeJobDB.document_id == doc_id,
                WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
            ).update({"status": "cancelled", "stage": "superseded_by_reprocess", "updated_at": now_utc}, synchronize_session=False)
            db.commit()
        except Exception as exc:
            try:
                db.rollback()
            except Exception:
                pass
            logger.debug("[BatchReprocess] DB run_id update skipped for %s: %s", doc_id, exc)
    return new_run_id


class BatchCancelledError(Exception):
    """Ném ra khi tiến trình xử lý hàng loạt bị dừng theo yêu cầu quản trị viên."""
    pass


def collect_corrupted_document_candidates(
    db: Any,
    doc_model: Any,
    chunk_model: Any,
    max_docs: int = 50,
) -> Tuple[int, List[Dict[str, str]]]:
    """Quét nhanh 10 chunk đầu mỗi giáo trình để tìm danh sách tài liệu bị lỗi font/CMap (bỏ qua khu cách ly)."""
    all_docs = [
        d for d in db.query(doc_model).order_by(doc_model.created_at.desc()).all()
        if str(getattr(d, "status", "") or "").lower() not in _EXCLUDED_BATCH_STATUSES
    ]
    candidates: List[Dict[str, str]] = []
    for doc in all_docs:
        chunks = db.query(chunk_model).filter_by(document_id=doc.id).limit(10).all()
        sample = "\n".join((c.text_snippet or "") for c in chunks)
        ev = VietnameseLexicalScorer.assess_text(sample)
        if ev.get("needs_ocr") or ev.get("broken_tokens", 0) >= 6:
            candidates.append({
                "id": str(doc.id),
                "name": str(doc.name or doc.id),
            })
        if len(candidates) >= max_docs:
            break
    return len(all_docs), candidates


def collect_rag_reindex_candidates(
    db: Any,
    doc_model: Any,
    max_docs: int = 200,
) -> Tuple[int, List[Dict[str, str]]]:
    """Lấy danh sách giáo trình để chạy lại chỉ mục RAG (ưu tiên tài liệu lỗi hoặc 0 trang trước)."""
    all_docs = [
        d for d in db.query(doc_model).order_by(doc_model.created_at.desc()).all()
        if str(getattr(d, "status", "") or "").lower() not in _EXCLUDED_BATCH_STATUSES
    ]
    priority: List[Dict[str, str]] = []
    regular: List[Dict[str, str]] = []
    for doc in all_docs:
        entry = {"id": str(doc.id), "name": str(doc.name or doc.id)}
        if getattr(doc, "status", "") == "error" or int(getattr(doc, "total_pages", 0) or 0) == 0:
            priority.append(entry)
        else:
            regular.append(entry)
    ordered = (priority + regular)[:max_docs]
    return len(all_docs), ordered


def _sample_spread_chunks(chunks: List[Any], limit: int = 24) -> List[Any]:
    """Lấy mẫu rải đều đầu-giữa-cuối tài liệu để không bỏ sót trang/chương sau bị lỗi font."""
    total = len(chunks)
    if total <= limit:
        return chunks
    head = chunks[:8]
    tail = chunks[-6:]
    mid_pool = chunks[8:-6]
    mid_slots = max(1, limit - len(head) - len(tail))
    step = len(mid_pool) / mid_slots
    mids = [mid_pool[min(len(mid_pool) - 1, int(k * step))] for k in range(mid_slots)]
    return head + mids + tail


def _has_vertical_type3_fragmentation(text: str) -> bool:
    """Phát hiện đoạn trích bị PDF Type3 vỡ từng chữ thành hàng dọc (vd: 'M\\nô\\nlô\\nLêi\\nnãi\\n®Çu')."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if len(lines) < 30:
        return False
    short_lines = sum(1 for ln in lines if len(ln) <= 12)
    return (short_lines / len(lines)) >= 0.72


def collect_font_and_rag_candidates(
    db: Any,
    doc_model: Any,
    chunk_model: Any,
    max_docs: int = 200,
    scope: str = "corrupted",
    doc_ids: Optional[List[str]] = None,
) -> Tuple[int, List[Dict[str, str]]]:
    """Quét kho giáo trình để lập hàng đợi Sửa lỗi Font & Đồng bộ RAG (theo checkbox doc_ids, chỉ cuốn lỗi hoặc toàn kho, luôn bỏ qua khu cách ly/đang xử lý)."""
    all_docs = [
        d for d in db.query(doc_model).order_by(doc_model.created_at.desc()).all()
        if str(getattr(d, "status", "") or "").lower() not in _EXCLUDED_BATCH_STATUSES
    ]
    selected_set = {str(x).strip() for x in (doc_ids or []) if str(x).strip()}
    if selected_set:
        doc_by_id = {str(d.id): d for d in all_docs}
        selected_docs = [
            doc_by_id[str(did).strip()]
            for did in (doc_ids or [])
            if str(did).strip() in doc_by_id
        ]
        ordered_selected = [
            {"id": str(d.id), "name": str(d.name or d.id)}
            for d in selected_docs[:max_docs]
        ]
        return len(all_docs), ordered_selected

    clean_scope = "all" if str(scope).strip().lower() == "all" else "corrupted"
    priority: List[Dict[str, str]] = []
    regular: List[Dict[str, str]] = []

    for doc in all_docs:
        entry = {"id": str(doc.id), "name": str(doc.name or doc.id)}
        is_broken_status = (
            getattr(doc, "status", "") == "error"
            or int(getattr(doc, "total_pages", 0) or 0) == 0
        )
        chunks = db.query(chunk_model).filter_by(document_id=doc.id).order_by(chunk_model.page_number).all()
        sampled = _sample_spread_chunks(chunks, limit=24)
        sample = "\n".join((c.text_snippet or "") for c in sampled)
        ev = VietnameseLexicalScorer.assess_text(sample) if sample.strip() else {"needs_ocr": True, "broken_tokens": 0}
        is_font_corrupted = bool(
            ev.get("needs_ocr")
            or int(ev.get("broken_tokens", 0) or 0) >= 3
            or _has_vertical_type3_fragmentation(sample)
            or any(ch in sample for ch in ("\ufffd", "\u25a0", "\u25a1", "\u25ae", "\u25af", "\u01a2", "\u01a3"))
            or any(("\u0080" <= ch <= "\u009f" or "\ue000" <= ch <= "\uefff" or "\uf100" <= ch <= "\uf8df") for ch in sample)
            or any(w in sample.lower() for w in ("dịng", "phịng", "lịng", "vịng", "địi"))
        )

        if is_broken_status or is_font_corrupted:
            priority.append(entry)
        elif clean_scope == "all":
            regular.append(entry)

    ordered = (priority + regular)[:max_docs] if clean_scope == "all" else priority[:max_docs]
    return len(all_docs), ordered

