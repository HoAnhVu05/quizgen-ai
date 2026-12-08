"""Background batch job & live progress state for Admin CMap font healing + RAG re-indexing."""

import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .vietnamese_lexical_scorer import VietnameseLexicalScorer

BATCH_REPROCESS_STATE_KEY = "task:batch:reprocess_corrupted"
_BATCH_LOCK = threading.Lock()


def collect_corrupted_document_candidates(
    db: Any,
    doc_model: Any,
    chunk_model: Any,
    max_docs: int = 50,
) -> Tuple[int, List[Dict[str, str]]]:
    """Quét nhanh 10 chunk đầu mỗi giáo trình để tìm danh sách tài liệu bị lỗi font/CMap."""
    all_docs = db.query(doc_model).order_by(doc_model.created_at.desc()).all()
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
    all_docs = db.query(doc_model).order_by(doc_model.created_at.desc()).all()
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


def read_batch_reprocess_status(cache_client: Any) -> Dict[str, Any]:
    """Đọc trạng thái tiến trình quét lỗi font / chạy lại RAG kèm phần trăm live của cuốn đang xử lý."""
    state = cache_client.get_json_state(BATCH_REPROCESS_STATE_KEY)
    if not isinstance(state, dict):
        return {
            "status": "idle",
            "mode": "font",
            "running": False,
            "scanned": 0,
            "total": 0,
            "processed": 0,
            "repairedCount": 0,
            "failedCount": 0,
            "overallPercent": 0,
            "currentDocId": None,
            "currentDocName": None,
            "currentDocProgress": 0,
            "currentDocStage": "",
            "startedAt": None,
            "finishedAt": None,
            "results": [],
        }

    running = bool(state.get("running", False))
    total = int(state.get("total", 0) or 0)
    processed = int(state.get("processed", 0) or 0)
    current_doc_id = state.get("currentDocId")
    doc_progress = 0
    doc_stage = ""

    if running and current_doc_id:
        up = cache_client.get_upload_progress(str(current_doc_id))
        if isinstance(up, dict):
            doc_progress = max(0, min(100, int(up.get("progress", 0) or 0)))
            doc_stage = str(up.get("stage", "") or "")

    if total <= 0:
        overall_percent = 100 if not running and state.get("status") == "completed" else 0
    elif not running:
        overall_percent = 100 if state.get("status") == "completed" else round((processed / total) * 100)
    else:
        overall_percent = min(99, max(1, round(((processed + doc_progress / 100.0) / total) * 100)))

    return {
        **state,
        "mode": state.get("mode") or "font",
        "running": running,
        "overallPercent": overall_percent,
        "currentDocProgress": doc_progress,
        "currentDocStage": doc_stage,
    }


def start_batch_reprocess_job(
    candidates: List[Dict[str, str]],
    scanned_total: int,
    cache_client: Any,
    session_factory: Callable[[], Any],
    reprocess_fn: Callable[..., Dict[str, Any]],
    mode: str = "font",
) -> Dict[str, Any]:
    """Khởi chạy worker nền sửa lỗi font hoặc chạy lại RAG tuần tự và cập nhật thanh tiến trình."""
    clean_mode = "rag" if mode == "rag" else "font"
    with _BATCH_LOCK:
        existing = cache_client.get_json_state(BATCH_REPROCESS_STATE_KEY)
        if isinstance(existing, dict) and existing.get("running"):
            return read_batch_reprocess_status(cache_client)

        now_ts = time.time()
        if not candidates:
            done_state: Dict[str, Any] = {
                "status": "completed",
                "mode": clean_mode,
                "running": False,
                "scanned": scanned_total,
                "total": 0,
                "processed": 0,
                "repairedCount": 0,
                "failedCount": 0,
                "currentDocId": None,
                "currentDocName": None,
                "startedAt": now_ts,
                "finishedAt": now_ts,
                "results": [],
            }
            cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, done_state, ttl=7200)
            return read_batch_reprocess_status(cache_client)

        initial_state: Dict[str, Any] = {
            "status": "running",
            "mode": clean_mode,
            "running": True,
            "scanned": scanned_total,
            "total": len(candidates),
            "processed": 0,
            "repairedCount": 0,
            "failedCount": 0,
            "currentDocId": candidates[0]["id"],
            "currentDocName": candidates[0]["name"],
            "startedAt": now_ts,
            "finishedAt": None,
            "results": [],
        }
        cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, initial_state, ttl=7200)

    def _worker() -> None:
        state = dict(initial_state)
        results: List[Dict[str, Any]] = []
        db = session_factory()
        try:
            for idx, item in enumerate(candidates):
                doc_id = item["id"]
                state["currentDocId"] = doc_id
                state["currentDocName"] = item["name"]
                state["processed"] = idx
                cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, state, ttl=7200)
                try:
                    try:
                        res = reprocess_fn(doc_id, db, clean_mode)
                    except TypeError:
                        res = reprocess_fn(doc_id, db)
                    results.append({**res, "name": item["name"], "status": "success"})
                    state["repairedCount"] = int(state.get("repairedCount", 0)) + 1
                except Exception as exc:
                    results.append({"document_id": doc_id, "name": item["name"], "status": "error", "error": str(exc)})
                    state["failedCount"] = int(state.get("failedCount", 0)) + 1

                state["processed"] = idx + 1
                state["results"] = results[-25:]
                cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, state, ttl=7200)
        finally:
            db.close()
            state["running"] = False
            state["status"] = "completed"
            state["currentDocId"] = None
            state["currentDocName"] = None
            state["finishedAt"] = time.time()
            cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, state, ttl=7200)

    thread = threading.Thread(target=_worker, daemon=True, name=f"batch-reprocess-{clean_mode}")
    thread.start()
    return read_batch_reprocess_status(cache_client)
