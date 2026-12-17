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

_EXCLUDED_BATCH_STATUSES = {
    "uploading",
    "screening",
    "extracting",
    "embedding",
    "awaiting_ocr_confirm",
    "cancelled",
    "quarantined",
    "appealing",
    "rejected_final",
}


def get_document_reprocess_lock(doc_id: str) -> threading.RLock:
    """Trả về RLock riêng theo từng document_id để chống xung đột giữa batch và thao tác đơn lẻ."""
    key = str(doc_id or "").strip()
    with _DOC_LOCKS_GUARD:
        lock = _DOC_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _DOC_LOCKS[key] = lock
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
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Gọi reprocess_fn tương thích ngược cả bản 2 tham số, 3 tham số và bản có cancel_check / run_id."""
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
        if run_id is not None and (has_var_kw or any(p.name == "run_id" for p in params)):
            kwargs["run_id"] = run_id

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


def prioritize_document_in_batch(
    doc_id: str,
    cache_client: Optional[Any] = None,
    skip_in_batch: bool = False,
) -> Dict[str, Any]:
    """
    Khi Admin bấm 'Xử lý lại & RAG' trên 1 dòng trong lúc batch đang chạy:
    - Nếu doc_id đang nằm ở hàng đợi pending -> đưa ngay lên vị trí đầu tiên (index 0 của phần pending),
      hoặc đánh dấu skip_in_batch=True để batch bỏ qua nếu luồng đơn lẻ tự xử lý ngay.
    - Nếu doc_id đang chạy -> báo caller phối hợp qua get_document_reprocess_lock(doc_id).
    """
    target_id = str(doc_id or "").strip()
    if not target_id:
        return {"prioritized": False, "reason": "empty_doc_id", "docId": target_id}

    eff_cache = cache_client or _ACTIVE_CACHE_CLIENT
    if eff_cache is None:
        try:
            from .cache import cache as _default_cache
            eff_cache = _default_cache
        except Exception:
            eff_cache = None

    with _STATE_LOCK:
        thread_alive = bool(_ACTIVE_WORKER_THREAD is not None and _ACTIVE_WORKER_THREAD.is_alive())
        if not thread_alive or _ACTIVE_QUEUE is None or _ACTIVE_STATE_DICT is None or not _ACTIVE_STATE_DICT.get("running"):
            return {"prioritized": False, "reason": "no_active_batch", "docId": target_id}

        cur_idx: Optional[int] = None
        first_pending_idx: Optional[int] = None
        for idx, it in enumerate(_ACTIVE_QUEUE):
            if first_pending_idx is None and it.get("status") == "pending":
                first_pending_idx = idx
            if it.get("id") == target_id:
                cur_idx = idx

        if cur_idx is None:
            return {"prioritized": False, "reason": "not_in_batch", "docId": target_id}

        target_item = _ACTIVE_QUEUE[cur_idx]
        cur_status = str(target_item.get("status") or "")
        if cur_status == "running":
            return {"prioritized": False, "alreadyRunning": True, "reason": "currently_running", "docId": target_id}
        if cur_status != "pending":
            return {"prioritized": False, "reason": f"already_{cur_status}", "docId": target_id}

        if skip_in_batch:
            target_item["status"] = "skipped"
            target_item["prioritized"] = True
            target_item["stage"] = "Đã tách sang xử lý đơn lẻ ưu tiên"
            _ACTIVE_STATE_DICT["processed"] = sum(
                1 for it in _ACTIVE_QUEUE if it.get("status") in ("success", "error", "cancelled", "skipped")
            )
            moved_to = cur_idx
        else:
            moved_to = first_pending_idx if first_pending_idx is not None else cur_idx
            if cur_idx != moved_to:
                item_obj = _ACTIVE_QUEUE.pop(cur_idx)
                _ACTIVE_QUEUE.insert(moved_to, item_obj)
            else:
                item_obj = target_item
            item_obj["prioritized"] = True
            item_obj["stage"] = "Được ưu tiên xử lý ngay..."

        _ACTIVE_STATE_DICT["lastHeartbeatAt"] = time.time()
        if eff_cache is not None:
            eff_cache.set_json_state(
                BATCH_REPROCESS_STATE_KEY,
                _clone_state_payload(_ACTIVE_STATE_DICT, _ACTIVE_QUEUE),
                ttl=7200,
            )
        return {
            "prioritized": True,
            "docId": target_id,
            "movedFrom": cur_idx,
            "movedTo": moved_to,
            "skippedInBatch": skip_in_batch,
        }


def cancel_batch_reprocess_job(cache_client: Any) -> Dict[str, Any]:
    """Dừng ngay tiến trình Quét Font & Đồng bộ RAG đang chạy, truyền cancel_check ngay lập tức và cập nhật từng mục sang 'cancelled'."""
    if _ACTIVE_CANCEL_EVENT is not None:
        _ACTIVE_CANCEL_EVENT.set()
    with _STATE_LOCK:
        now_ts = time.time()
        active_doc_id: Optional[str] = None
        if isinstance(_ACTIVE_STATE_DICT, dict) and _ACTIVE_STATE_DICT.get("running"):
            active_doc_id = _ACTIVE_STATE_DICT.get("currentDocId")
            _ACTIVE_STATE_DICT["running"] = False
            _ACTIVE_STATE_DICT["status"] = "cancelled"
            _ACTIVE_STATE_DICT["finishedAt"] = now_ts
            _ACTIVE_STATE_DICT["lastHeartbeatAt"] = now_ts
            _ACTIVE_STATE_DICT["currentDocId"] = None
            _ACTIVE_STATE_DICT["currentDocName"] = None
            if _ACTIVE_QUEUE is not None:
                for it in _ACTIVE_QUEUE:
                    if it.get("status") == "pending":
                        it["status"] = "cancelled"
                        it["stage"] = "Đã dừng bởi quản trị viên"
                    elif it.get("status") == "running":
                        it["status"] = "cancelled"
                        it["stage"] = "Đã dừng giữa chừng"

        state = cache_client.get_json_state(BATCH_REPROCESS_STATE_KEY)
        if isinstance(state, dict) and state.get("running"):
            active_doc_id = active_doc_id or state.get("currentDocId")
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
        elif isinstance(_ACTIVE_STATE_DICT, dict) and _ACTIVE_QUEUE is not None:
            cache_client.set_json_state(
                BATCH_REPROCESS_STATE_KEY,
                _clone_state_payload(_ACTIVE_STATE_DICT, _ACTIVE_QUEUE),
                ttl=7200,
            )

        if active_doc_id and cache_client is not None and hasattr(cache_client, "set_cancel_flag"):
            try:
                cache_client.set_cancel_flag(str(active_doc_id))
            except Exception as exc:
                logger.warning("[BatchReprocess] Propagate cancel flag warning for %s: %s", active_doc_id, exc)
    return read_batch_reprocess_status(cache_client)


def _filter_eligible_candidates(
    candidates: List[Dict[str, str]],
    session_factory: Callable[[], Any],
    doc_ids: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    """Lọc theo doc_ids (nếu có) và luôn loại bỏ các tài liệu thuộc khu cách ly / đang xử lý."""
    clean_doc_ids = list(dict.fromkeys(str(x).strip() for x in (doc_ids or []) if str(x).strip()))
    cand_list = list(candidates or [])

    if clean_doc_ids:
        cand_map = {str(c["id"]): c for c in cand_list if isinstance(c, dict) and c.get("id")}
        cand_list = [cand_map[did] if did in cand_map else {"id": did, "name": ""} for did in clean_doc_ids]

    if not cand_list:
        return []

    try:
        from .models import DocumentDB

        db = session_factory()
        try:
            if hasattr(db, "query"):
                ids = [str(c["id"]) for c in cand_list if c.get("id")]
                rows = db.query(DocumentDB.id, DocumentDB.name, DocumentDB.status).filter(DocumentDB.id.in_(ids)).all()
                if rows:
                    row_map = {str(r[0]): (str(r[1] or r[0]), str(r[2] or "").lower()) for r in rows}
                    filtered: List[Dict[str, str]] = []
                    for c in cand_list:
                        cid = str(c["id"])
                        info = row_map.get(cid)
                        if info is None:
                            continue
                        db_name, db_status = info
                        if db_status in _EXCLUDED_BATCH_STATUSES:
                            continue
                        filtered.append({"id": cid, "name": str(c.get("name") or db_name)})
                    return filtered
        finally:
            if hasattr(db, "close"):
                db.close()
    except Exception as exc:
        logger.debug("[BatchReprocess] Candidate DB eligibility check skipped: %s", exc)

    return [
        {"id": str(c["id"]), "name": str(c.get("name") or c["id"])}
        for c in cand_list
        if str(c.get("status") or "").lower() not in _EXCLUDED_BATCH_STATUSES
    ]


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

            db = session_factory()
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
                    try:
                        with get_document_reprocess_lock(doc_id):
                            if job_cancel.is_set() or _is_superseded():
                                raise BatchCancelledError("Đã dừng bởi quản trị viên")
                            doc_run_id = prepare_single_document_reprocess(doc_id, db, cache_client)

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
                                db,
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
