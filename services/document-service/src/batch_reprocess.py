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


_EXCLUDED_BATCH_STATUSES = {
    "screening",
    "awaiting_ocr_confirm",
    "cancelled",
    "quarantined",
    "appealing",
    "rejected_final",
}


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
) -> Tuple[int, List[Dict[str, str]]]:
    """Quét kho giáo trình để lập hàng đợi Sửa lỗi Font & Đồng bộ RAG (chỉ cuốn lỗi/0 trang hoặc toàn kho, bỏ qua khu cách ly)."""
    all_docs = [
        d for d in db.query(doc_model).order_by(doc_model.created_at.desc()).all()
        if str(getattr(d, "status", "") or "").lower() not in _EXCLUDED_BATCH_STATUSES
    ]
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


def _idle_batch_status() -> Dict[str, Any]:
    return {
        "status": "idle",
        "mode": "unified",
        "scope": "corrupted",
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
        "lastHeartbeatAt": None,
        "results": [],
        "items": [],
    }


def recover_orphaned_batch_state(
    cache_client: Any,
    reason: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Phát hiện và giải phóng ngay trạng thái batch mồ côi trong Redis
    (khi workerInstanceId khác process hiện tại, thread worker đã chết, hoặc heartbeat quá hạn > 120s).
    """
    with _STATE_LOCK:
        state = cache_client.get_json_state(BATCH_REPROCESS_STATE_KEY)
        if not isinstance(state, dict) or not state.get("running"):
            return state

        now_ts = time.time()
        owner_id = state.get("workerInstanceId")
        state_run_id = state.get("runId")
        hb_ts = float(state.get("lastHeartbeatAt") or state.get("startedAt") or 0)
        thread_alive = bool(_ACTIVE_WORKER_THREAD is not None and _ACTIVE_WORKER_THREAD.is_alive())
        stale_hb = hb_ts > 0 and (now_ts - hb_ts) > BATCH_HEARTBEAT_STALE_SECONDS
        same_run = bool(not _ACTIVE_RUN_ID or not state_run_id or state_run_id == _ACTIVE_RUN_ID)

        is_orphaned = (
            owner_id != WORKER_INSTANCE_ID
            or not same_run
            or not thread_alive
            or stale_hb
        )
        if not is_orphaned:
            return state

        recovered = dict(state)
        recovered_items: List[Dict[str, Any]] = []
        stop_msg = reason or "Bị gián đoạn khi máy chủ khởi động lại — bấm chạy lại"
        for it in (state.get("items") or []):
            if not isinstance(it, dict):
                continue
            item_copy = dict(it)
            if item_copy.get("status") == "running":
                item_copy["status"] = "error"
                item_copy["error"] = "interrupted_by_restart"
                item_copy["stage"] = stop_msg
            recovered_items.append(item_copy)

        recovered["running"] = False
        recovered["status"] = "interrupted"
        recovered["finishedAt"] = now_ts
        recovered["lastHeartbeatAt"] = now_ts
        recovered["currentDocId"] = None
        recovered["currentDocName"] = None
        recovered["items"] = recovered_items

        cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, recovered, ttl=7200)
        logger.warning(
            "[BatchReprocess] Recovered orphaned batch state (owner=%s, current=%s, thread_alive=%s, stale_hb=%s).",
            owner_id,
            WORKER_INSTANCE_ID,
            thread_alive,
            stale_hb,
        )
        return recovered


def _clone_state_payload(state: Dict[str, Any], items_live: List[Dict[str, Any]]) -> Dict[str, Any]:
    payload = dict(state)
    payload["items"] = [dict(it) for it in items_live]
    return payload


def _invoke_reprocess_fn(
    reprocess_fn: Callable[..., Dict[str, Any]],
    doc_id: str,
    db: Any,
    clean_mode: str,
    cancel_check: Callable[[], bool],
) -> Dict[str, Any]:
    """Gọi reprocess_fn tương thích ngược cả bản 2 tham số, 3 tham số và bản có cancel_check."""
    try:
        sig = inspect.signature(reprocess_fn)
        params = list(sig.parameters.values())
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
        has_var_pos = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
        pos_params = [
            p for p in params
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        kwargs: Dict[str, Any] = {}
        if has_var_kw or any(p.name == "cancel_check" for p in params):
            kwargs["cancel_check"] = cancel_check

        if has_var_pos or len(pos_params) >= 3:
            return reprocess_fn(doc_id, db, clean_mode, **kwargs)
        return reprocess_fn(doc_id, db, **kwargs)
    except (ValueError, TypeError):
        return reprocess_fn(doc_id, db)


def read_batch_reprocess_status(cache_client: Any) -> Dict[str, Any]:
    """Đọc trạng thái tiến trình Sửa Font & Đồng bộ RAG kèm % tổng, heartbeat và tiến trình con từng giáo trình."""
    state = recover_orphaned_batch_state(cache_client)
    if not isinstance(state, dict):
        return _idle_batch_status()

    running = bool(state.get("running", False))
    total = int(state.get("total", 0) or 0)
    processed = int(state.get("processed", 0) or 0)
    current_doc_id = state.get("currentDocId")
    doc_progress = 0
    doc_stage = ""

    raw_items = state.get("items") or []
    items: List[Dict[str, Any]] = [dict(it) for it in raw_items if isinstance(it, dict)]

    if running and current_doc_id:
        up = cache_client.get_upload_progress(str(current_doc_id))
        if isinstance(up, dict):
            doc_progress = max(0, min(100, int(up.get("progress", 0) or 0)))
            doc_stage = str(up.get("stage", "") or "")
        for it in items:
            if it.get("id") == str(current_doc_id):
                it["status"] = "running"
                it["progress"] = max(int(it.get("progress", 0) or 0), doc_progress)
                if doc_stage:
                    it["stage"] = doc_stage

    if total <= 0:
        overall_percent = 100 if not running and state.get("status") == "completed" else 0
    elif not running:
        overall_percent = 100 if state.get("status") == "completed" else round((processed / total) * 100)
    else:
        overall_percent = min(99, max(1, round(((processed + doc_progress / 100.0) / total) * 100)))

    return {
        **state,
        "mode": state.get("mode") or "unified",
        "scope": state.get("scope") or ("all" if state.get("mode") == "rag" else "corrupted"),
        "running": running,
        "overallPercent": overall_percent,
        "currentDocProgress": doc_progress,
        "currentDocStage": doc_stage,
        "lastHeartbeatAt": state.get("lastHeartbeatAt"),
        "items": items,
    }


def cancel_batch_reprocess_job(cache_client: Any) -> Dict[str, Any]:
    """Dừng ngay tiến trình Quét Font & Đồng bộ RAG đang chạy và mở khóa UI cho lần chạy tiếp theo."""
    if _ACTIVE_CANCEL_EVENT is not None:
        _ACTIVE_CANCEL_EVENT.set()
    with _STATE_LOCK:
        state = cache_client.get_json_state(BATCH_REPROCESS_STATE_KEY)
        if isinstance(state, dict) and state.get("running"):
            now_ts = time.time()
            updated = dict(state)
            updated_items: List[Dict[str, Any]] = []
            for it in (state.get("items") or []):
                if not isinstance(it, dict):
                    continue
                item_copy = dict(it)
                if item_copy.get("status") == "pending":
                    item_copy["status"] = "cancelled"
                    item_copy["stage"] = "Đã dừng bởi quản trị viên"
                elif item_copy.get("status") == "running":
                    item_copy["status"] = "cancelled"
                    item_copy["stage"] = "Đã dừng giữa chừng"
                updated_items.append(item_copy)

            updated["running"] = False
            updated["status"] = "cancelled"
            updated["finishedAt"] = now_ts
            updated["lastHeartbeatAt"] = now_ts
            updated["currentDocId"] = None
            updated["currentDocName"] = None
            updated["items"] = updated_items
            cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, updated, ttl=7200)
    return read_batch_reprocess_status(cache_client)


def start_batch_reprocess_job(
    candidates: List[Dict[str, str]],
    scanned_total: int,
    cache_client: Any,
    session_factory: Callable[[], Any],
    reprocess_fn: Callable[..., Dict[str, Any]],
    mode: str = "unified",
    scope: str = "corrupted",
) -> Dict[str, Any]:
    """Khởi chạy worker nền sửa lỗi font + đồng bộ RAG tuần tự kèm heartbeat, tự phục hồi và hỗ trợ hủy ngang."""
    global _ACTIVE_WORKER_THREAD, _ACTIVE_CANCEL_EVENT, _ACTIVE_RUN_ID

    clean_mode = "rag" if mode == "rag" else ("unified" if mode == "unified" else "font")
    clean_scope = "all" if (scope == "all" or clean_mode == "rag") else "corrupted"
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

        now_ts = time.time()
        if not candidates:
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
            for c in candidates
        ]

        initial_state: Dict[str, Any] = {
            "status": "running",
            "mode": clean_mode,
            "scope": clean_scope,
            "running": True,
            "workerInstanceId": WORKER_INSTANCE_ID,
            "runId": run_id,
            "scanned": scanned_total,
            "total": len(candidates),
            "processed": 0,
            "repairedCount": 0,
            "failedCount": 0,
            "currentDocId": candidates[0]["id"],
            "currentDocName": candidates[0]["name"],
            "startedAt": now_ts,
            "finishedAt": None,
            "lastHeartbeatAt": now_ts,
            "results": [],
            "items": item_states,
        }

        def _worker() -> None:
            state = dict(initial_state)
            items_live: List[Dict[str, Any]] = [dict(it) for it in item_states]
            results: List[Dict[str, Any]] = []
            stop_hb = threading.Event()

            def _is_superseded() -> bool:
                return _ACTIVE_RUN_ID is not None and _ACTIVE_RUN_ID != run_id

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

            db = session_factory()
            try:
                for idx, item in enumerate(candidates):
                    if job_cancel.is_set() or _is_superseded():
                        break

                    doc_id = item["id"]
                    with _STATE_LOCK:
                        if _is_superseded():
                            break
                        state["currentDocId"] = doc_id
                        state["currentDocName"] = item["name"]
                        state["processed"] = idx
                        state["lastHeartbeatAt"] = time.time()
                        items_live[idx]["status"] = "running"
                        items_live[idx]["progress"] = 5
                        items_live[idx]["stage"] = "Đang phân tích font & vector RAG..."
                        cache_client.set_json_state(
                            BATCH_REPROCESS_STATE_KEY,
                            _clone_state_payload(state, items_live),
                            ttl=7200,
                        )

                    try:
                        res = _invoke_reprocess_fn(
                            reprocess_fn,
                            doc_id,
                            db,
                            clean_mode,
                            job_cancel.is_set,
                        )
                        if job_cancel.is_set() or _is_superseded():
                            with _STATE_LOCK:
                                items_live[idx]["status"] = "cancelled"
                                items_live[idx]["stage"] = "Đã dừng giữa chừng"
                            break

                        chunks_cnt = int((res or {}).get("chunksCount") or (res or {}).get("chunks_count") or 0)
                        results.append({**(res or {}), "name": item["name"], "status": "success"})
                        with _STATE_LOCK:
                            state["repairedCount"] = int(state.get("repairedCount", 0)) + 1
                            items_live[idx]["status"] = "success"
                            items_live[idx]["progress"] = 100
                            items_live[idx]["chunksCount"] = chunks_cnt
                            items_live[idx]["stage"] = f"Đã đồng bộ {chunks_cnt} chunks RAG" if chunks_cnt else "Hoàn tất"
                    except Exception as exc:
                        is_cancel_exc = (
                            isinstance(exc, BatchCancelledError)
                            or type(exc).__name__ == "DocumentProcessingCancelled"
                            or job_cancel.is_set()
                        )
                        if is_cancel_exc:
                            with _STATE_LOCK:
                                items_live[idx]["status"] = "cancelled"
                                items_live[idx]["stage"] = "Đã dừng bởi quản trị viên"
                            break

                        err_txt = str(exc)[:180]
                        results.append({"document_id": doc_id, "name": item["name"], "status": "error", "error": err_txt})
                        with _STATE_LOCK:
                            state["failedCount"] = int(state.get("failedCount", 0)) + 1
                            items_live[idx]["status"] = "error"
                            items_live[idx]["progress"] = 0
                            items_live[idx]["error"] = err_txt
                            items_live[idx]["stage"] = f"Lỗi: {err_txt[:90]}"

                    with _STATE_LOCK:
                        if _is_superseded() or job_cancel.is_set():
                            break
                        state["processed"] = idx + 1
                        state["results"] = results[-25:]
                        state["lastHeartbeatAt"] = time.time()
                        cache_client.set_json_state(
                            BATCH_REPROCESS_STATE_KEY,
                            _clone_state_payload(state, items_live),
                            ttl=7200,
                        )
            finally:
                stop_hb.set()
                try:
                    db.close()
                except Exception:
                    pass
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

        thread = threading.Thread(target=_worker, daemon=True, name=f"batch-reprocess-{clean_mode}")
        _ACTIVE_WORKER_THREAD = thread
        cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, initial_state, ttl=7200)
        thread.start()

    return read_batch_reprocess_status(cache_client)
