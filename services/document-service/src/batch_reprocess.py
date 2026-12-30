"""Background batch job & live progress state for Admin CMap font healing + RAG re-indexing."""

import inspect
import logging
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

from .vietnamese_lexical_scorer import VietnameseLexicalScorer

logger = logging.getLogger("document-service.batch")

BATCH_REPROCESS_STATE_KEY = "task:batch:reprocess_corrupted"
BATCH_HEARTBEAT_INTERVAL_SECONDS = 10.0
BATCH_HEARTBEAT_STALE_SECONDS = 120.0

WORKER_INSTANCE_ID = uuid.uuid4().hex
_BATCH_LOCK = threading.Lock()
_STATE_LOCK = threading.Lock()
_ACTIVE_WORKER_THREAD: Optional[threading.Thread] = None
_ACTIVE_CANCEL_EVENT: Optional[threading.Event] = None
_ACTIVE_RUN_ID: Optional[str] = None
_ACTIVE_QUEUE: Optional[List[Dict[str, Any]]] = None
_ACTIVE_STATE_DICT: Optional[Dict[str, Any]] = None
_ACTIVE_CACHE_CLIENT: Optional[Any] = None

_DOC_LOCKS_GUARD = threading.Lock()
_DOC_LOCKS: Dict[str, threading.RLock] = {}


from .batch_reprocess_candidates import (
    BatchCancelledError,
    _EXCLUDED_BATCH_STATUSES,
    _has_vertical_type3_fragmentation,
    _sample_spread_chunks,
    collect_corrupted_document_candidates,
    collect_font_and_rag_candidates,
    collect_rag_reindex_candidates,
    get_document_reprocess_lock,
    prepare_single_document_reprocess,
)
from .batch_reprocess_control import (
    _clone_state_payload,
    _filter_eligible_candidates,
    _idle_batch_status,
    _invoke_reprocess_fn,
    cancel_batch_reprocess_job,
    prioritize_document_in_batch,
    read_batch_reprocess_status,
    recover_orphaned_batch_state,
)


def start_batch_reprocess_job(
    candidates: List[Dict[str, str]],
    scanned_total: int,
    cache_client: Any,
    session_factory: Callable[[], Any],
    reprocess_fn: Callable[..., Dict[str, Any]],
    mode: str = "unified",
    scope: str = "corrupted",
    doc_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Khởi chạy worker nền sửa lỗi font + đồng bộ RAG tuần tự kèm heartbeat, tự phục hồi, ưu tiên dòng đơn lẻ và hỗ trợ hủy ngang."""
    global _ACTIVE_WORKER_THREAD, _ACTIVE_CANCEL_EVENT, _ACTIVE_RUN_ID
    global _ACTIVE_QUEUE, _ACTIVE_STATE_DICT, _ACTIVE_CACHE_CLIENT

    clean_mode = (
        "rag"
        if mode == "rag"
        else ("font" if mode == "font" else ("force_reparse" if mode == "force_reparse" else "unified"))
    )
    clean_scope = "selected" if doc_ids else ("all" if (scope == "all" or clean_mode == "rag") else "corrupted")
    with _BATCH_LOCK:
        existing = recover_orphaned_batch_state(cache_client)
        if isinstance(existing, dict) and existing.get("running"):
            return read_batch_reprocess_status(cache_client)

        if _ACTIVE_CANCEL_EVENT is not None:
            _ACTIVE_CANCEL_EVENT.set()
        job_cancel = threading.Event()
        run_id = uuid.uuid4().hex
        _ACTIVE_CANCEL_EVENT = job_cancel
        _ACTIVE_RUN_ID = run_id

        effective_candidates = _filter_eligible_candidates(candidates, session_factory, doc_ids=doc_ids)

        now_ts = time.time()
        if not effective_candidates:
            _ACTIVE_QUEUE = None
            _ACTIVE_STATE_DICT = None
            _ACTIVE_CACHE_CLIENT = cache_client
            done_state: Dict[str, Any] = {
                "status": "completed",
                "mode": clean_mode,
                "scope": clean_scope,
                "running": False,
                "workerInstanceId": WORKER_INSTANCE_ID,
                "runId": run_id,
                "scanned": scanned_total,
                "total": 0,
                "processed": 0,
                "repairedCount": 0,
                "failedCount": 0,
                "currentDocId": None,
                "currentDocName": None,
                "startedAt": now_ts,
                "finishedAt": now_ts,
                "lastHeartbeatAt": now_ts,
                "results": [],
                "items": [],
            }
            cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, done_state, ttl=7200)
            return read_batch_reprocess_status(cache_client)

        item_states: List[Dict[str, Any]] = [
            {
                "id": c["id"],
                "name": c["name"],
                "status": "pending",
                "progress": 0,
                "stage": "Đang chờ tới lượt...",
                "chunksCount": 0,
                "error": "",
            }
            for c in effective_candidates
        ]

        initial_state: Dict[str, Any] = {
            "status": "running",
            "mode": clean_mode,
            "scope": clean_scope,
            "running": True,
            "workerInstanceId": WORKER_INSTANCE_ID,
            "runId": run_id,
            "scanned": scanned_total,
            "total": len(effective_candidates),
            "processed": 0,
            "repairedCount": 0,
            "failedCount": 0,
            "currentDocId": effective_candidates[0]["id"],
            "currentDocName": effective_candidates[0]["name"],
            "startedAt": now_ts,
            "finishedAt": None,
            "lastHeartbeatAt": now_ts,
            "results": [],
            "items": item_states,
        }

        state = dict(initial_state)
        items_live: List[Dict[str, Any]] = [dict(it) for it in item_states]
        _ACTIVE_STATE_DICT = state
        _ACTIVE_QUEUE = items_live
        _ACTIVE_CACHE_CLIENT = cache_client

        def _worker() -> None:
            global _ACTIVE_QUEUE, _ACTIVE_STATE_DICT
            results: List[Dict[str, Any]] = []
            stop_hb = threading.Event()

            def _is_superseded() -> bool:
                return _ACTIVE_RUN_ID is not None and _ACTIVE_RUN_ID != run_id

            def _count_processed() -> int:
                return sum(
                    1 for it in items_live if it.get("status") in ("success", "error", "cancelled", "skipped")
                )

            def _heartbeat_loop() -> None:
                while not stop_hb.wait(BATCH_HEARTBEAT_INTERVAL_SECONDS):
                    with _STATE_LOCK:
                        if not state.get("running") or _is_superseded() or job_cancel.is_set():
                            break
                        state["lastHeartbeatAt"] = time.time()
                        cache_client.set_json_state(
                            BATCH_REPROCESS_STATE_KEY,
                            _clone_state_payload(state, items_live),
                            ttl=7200,
                        )

            hb_thread = threading.Thread(target=_heartbeat_loop, daemon=True, name=f"batch-hb-{clean_mode}")
            hb_thread.start()

            try:
                while True:
                    if job_cancel.is_set() or _is_superseded():
                        break

                    cur_idx: Optional[int] = None
                    item: Optional[Dict[str, Any]] = None
                    with _STATE_LOCK:
                        if _is_superseded() or job_cancel.is_set():
                            break
                        for i, it in enumerate(items_live):
                            if it.get("status") == "pending":
                                cur_idx = i
                                item = dict(it)
                                break
                        if cur_idx is None or item is None:
                            break
                        doc_id = str(item["id"])
                        state["currentDocId"] = doc_id
                        state["currentDocName"] = item["name"]
                        state["processed"] = _count_processed()
                        state["lastHeartbeatAt"] = time.time()
                        items_live[cur_idx]["status"] = "running"
                        items_live[cur_idx]["progress"] = 5
                        items_live[cur_idx]["stage"] = "Đang phân tích font & vector RAG..."
                        cache_client.set_json_state(
                            BATCH_REPROCESS_STATE_KEY,
                            _clone_state_payload(state, items_live),
                            ttl=7200,
                        )

                    doc_id = str(item["id"])
                    doc_db = session_factory()
                    try:
                        with get_document_reprocess_lock(doc_id):
                            if job_cancel.is_set() or _is_superseded():
                                raise BatchCancelledError("Đã dừng bởi quản trị viên")
                            doc_run_id = prepare_single_document_reprocess(doc_id, doc_db, cache_client)

                            def _doc_cancel_check(d_id: str = doc_id, r_id: str = doc_run_id) -> bool:
                                if job_cancel.is_set() or _is_superseded():
                                    return True
                                if cache_client is not None and hasattr(cache_client, "is_run_stale_or_cancelled"):
                                    try:
                                        return bool(cache_client.is_run_stale_or_cancelled(d_id, r_id))
                                    except Exception:
                                        return False
                                return False

                            res = _invoke_reprocess_fn(
                                reprocess_fn,
                                doc_id,
                                doc_db,
                                clean_mode,
                                _doc_cancel_check,
                                run_id=doc_run_id,
                            )

                        if job_cancel.is_set() or _is_superseded():
                            with _STATE_LOCK:
                                items_live[cur_idx]["status"] = "cancelled"
                                items_live[cur_idx]["stage"] = "Đã dừng giữa chừng"
                            break

                        chunks_cnt = int((res or {}).get("chunksCount") or (res or {}).get("chunks_count") or 0)
                        results.append({**(res or {}), "name": item["name"], "status": "success"})
                        with _STATE_LOCK:
                            state["repairedCount"] = int(state.get("repairedCount", 0)) + 1
                            items_live[cur_idx]["status"] = "success"
                            items_live[cur_idx]["progress"] = 100
                            items_live[cur_idx]["chunksCount"] = chunks_cnt
                            items_live[cur_idx]["stage"] = f"Đã đồng bộ {chunks_cnt} chunks RAG" if chunks_cnt else "Hoàn tất"
                    except Exception as exc:
                        try:
                            doc_db.rollback()
                        except Exception:
                            pass
                        batch_stopped = (
                            isinstance(exc, BatchCancelledError)
                            or job_cancel.is_set()
                            or _is_superseded()
                        )
                        if batch_stopped:
                            with _STATE_LOCK:
                                items_live[cur_idx]["status"] = "cancelled"
                                items_live[cur_idx]["stage"] = "Đã dừng bởi quản trị viên"
                            break

                        if type(exc).__name__ == "DocumentProcessingCancelled":
                            results.append({"document_id": doc_id, "name": item["name"], "status": "skipped"})
                            with _STATE_LOCK:
                                items_live[cur_idx]["status"] = "skipped"
                                items_live[cur_idx]["prioritized"] = True
                                items_live[cur_idx]["stage"] = "Đã tách sang xử lý đơn lẻ ưu tiên"
                        else:
                            err_txt = str(exc)[:180]
                            results.append({"document_id": doc_id, "name": item["name"], "status": "error", "error": err_txt})
                            with _STATE_LOCK:
                                state["failedCount"] = int(state.get("failedCount", 0)) + 1
                                items_live[cur_idx]["status"] = "error"
                                items_live[cur_idx]["progress"] = 0
                                items_live[cur_idx]["error"] = err_txt
                                items_live[cur_idx]["stage"] = f"Lỗi: {err_txt[:90]}"
                    finally:
                        try:
                            doc_db.close()
                        except Exception:
                            pass

                    with _STATE_LOCK:
                        if _is_superseded() or job_cancel.is_set():
                            break
                        state["processed"] = _count_processed()
                        state["results"] = results[-25:]
                        state["lastHeartbeatAt"] = time.time()
                        cache_client.set_json_state(
                            BATCH_REPROCESS_STATE_KEY,
                            _clone_state_payload(state, items_live),
                            ttl=7200,
                        )
            finally:
                stop_hb.set()
                with _STATE_LOCK:
                    if not _is_superseded():
                        now_done = time.time()
                        was_cancelled = job_cancel.is_set()
                        if was_cancelled:
                            for it in items_live:
                                if it.get("status") in ("pending", "running"):
                                    it["status"] = "cancelled"
                                    it["stage"] = "Đã dừng bởi quản trị viên"
                            state["status"] = "cancelled"
                        else:
                            state["status"] = "completed"
                        state["processed"] = _count_processed()
                        state["running"] = False
                        state["currentDocId"] = None
                        state["currentDocName"] = None
                        state["finishedAt"] = now_done
                        state["lastHeartbeatAt"] = now_done
                        cache_client.set_json_state(
                            BATCH_REPROCESS_STATE_KEY,
                            _clone_state_payload(state, items_live),
                            ttl=7200,
                        )
                        _ACTIVE_QUEUE = None
                        _ACTIVE_STATE_DICT = None

        thread = threading.Thread(target=_worker, daemon=True, name=f"batch-reprocess-{clean_mode}")
        _ACTIVE_WORKER_THREAD = thread
        cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, _clone_state_payload(state, items_live), ttl=7200)
        thread.start()

    return read_batch_reprocess_status(cache_client)
