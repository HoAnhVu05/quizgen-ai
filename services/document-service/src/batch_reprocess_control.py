# -*- coding: utf-8 -*-
"""Status, recovery, prioritize & cancel helpers for batch reprocess."""

from __future__ import annotations

import inspect
import logging
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .batch_reprocess_candidates import _EXCLUDED_BATCH_STATUSES

logger = logging.getLogger("document-service.batch")

def _br():
    return sys.modules[f"{__package__}.batch_reprocess"]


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
    with _br()._STATE_LOCK:
        state = cache_client.get_json_state(_br().BATCH_REPROCESS_STATE_KEY)
        if not isinstance(state, dict) or not state.get("running"):
            return state

        now_ts = time.time()
        owner_id = state.get("workerInstanceId")
        state_run_id = state.get("runId")
        hb_ts = float(state.get("lastHeartbeatAt") or state.get("startedAt") or 0)
        thread_alive = bool(_br()._ACTIVE_WORKER_THREAD is not None and _br()._ACTIVE_WORKER_THREAD.is_alive())
        stale_hb = hb_ts > 0 and (now_ts - hb_ts) > _br().BATCH_HEARTBEAT_STALE_SECONDS
        same_run = bool(not _br()._ACTIVE_RUN_ID or not state_run_id or state_run_id == _br()._ACTIVE_RUN_ID)

        is_orphaned = (
            owner_id != _br().WORKER_INSTANCE_ID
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

        cache_client.set_json_state(_br().BATCH_REPROCESS_STATE_KEY, recovered, ttl=7200)
        logger.warning(
            "[BatchReprocess] Recovered orphaned batch state (owner=%s, current=%s, thread_alive=%s, stale_hb=%s).",
            owner_id,
            _br().WORKER_INSTANCE_ID,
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

    eff_cache = cache_client or _br()._ACTIVE_CACHE_CLIENT
    if eff_cache is None:
        try:
            from .cache import cache as _default_cache
            eff_cache = _default_cache
        except Exception:
            eff_cache = None

    with _br()._STATE_LOCK:
        thread_alive = bool(_br()._ACTIVE_WORKER_THREAD is not None and _br()._ACTIVE_WORKER_THREAD.is_alive())
        if not thread_alive or _br()._ACTIVE_QUEUE is None or _br()._ACTIVE_STATE_DICT is None or not _br()._ACTIVE_STATE_DICT.get("running"):
            return {"prioritized": False, "reason": "no_active_batch", "docId": target_id}

        cur_idx: Optional[int] = None
        first_pending_idx: Optional[int] = None
        for idx, it in enumerate(_br()._ACTIVE_QUEUE):
            if first_pending_idx is None and it.get("status") == "pending":
                first_pending_idx = idx
            if it.get("id") == target_id:
                cur_idx = idx

        if cur_idx is None:
            return {"prioritized": False, "reason": "not_in_batch", "docId": target_id}

        target_item = _br()._ACTIVE_QUEUE[cur_idx]
        cur_status = str(target_item.get("status") or "")
        if cur_status == "running":
            return {"prioritized": False, "alreadyRunning": True, "reason": "currently_running", "docId": target_id}
        if cur_status != "pending":
            return {"prioritized": False, "reason": f"already_{cur_status}", "docId": target_id}

        if skip_in_batch:
            target_item["status"] = "skipped"
            target_item["prioritized"] = True
            target_item["stage"] = "Đã tách sang xử lý đơn lẻ ưu tiên"
            _br()._ACTIVE_STATE_DICT["processed"] = sum(
                1 for it in _br()._ACTIVE_QUEUE if it.get("status") in ("success", "error", "cancelled", "skipped")
            )
            moved_to = cur_idx
        else:
            moved_to = first_pending_idx if first_pending_idx is not None else cur_idx
            if cur_idx != moved_to:
                item_obj = _br()._ACTIVE_QUEUE.pop(cur_idx)
                _br()._ACTIVE_QUEUE.insert(moved_to, item_obj)
            else:
                item_obj = target_item
            item_obj["prioritized"] = True
            item_obj["stage"] = "Được ưu tiên xử lý ngay..."

        _br()._ACTIVE_STATE_DICT["lastHeartbeatAt"] = time.time()
        if eff_cache is not None:
            eff_cache.set_json_state(
                _br().BATCH_REPROCESS_STATE_KEY,
                _clone_state_payload(_br()._ACTIVE_STATE_DICT, _br()._ACTIVE_QUEUE),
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
    if _br()._ACTIVE_CANCEL_EVENT is not None:
        _br()._ACTIVE_CANCEL_EVENT.set()
    with _br()._STATE_LOCK:
        now_ts = time.time()
        active_doc_id: Optional[str] = None
        if isinstance(_br()._ACTIVE_STATE_DICT, dict) and _br()._ACTIVE_STATE_DICT.get("running"):
            active_doc_id = _br()._ACTIVE_STATE_DICT.get("currentDocId")
            _br()._ACTIVE_STATE_DICT["running"] = False
            _br()._ACTIVE_STATE_DICT["status"] = "cancelled"
            _br()._ACTIVE_STATE_DICT["finishedAt"] = now_ts
            _br()._ACTIVE_STATE_DICT["lastHeartbeatAt"] = now_ts
            _br()._ACTIVE_STATE_DICT["currentDocId"] = None
            _br()._ACTIVE_STATE_DICT["currentDocName"] = None
            if _br()._ACTIVE_QUEUE is not None:
                for it in _br()._ACTIVE_QUEUE:
                    if it.get("status") == "pending":
                        it["status"] = "cancelled"
                        it["stage"] = "Đã dừng bởi quản trị viên"
                    elif it.get("status") == "running":
                        it["status"] = "cancelled"
                        it["stage"] = "Đã dừng giữa chừng"

        state = cache_client.get_json_state(_br().BATCH_REPROCESS_STATE_KEY)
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
            cache_client.set_json_state(_br().BATCH_REPROCESS_STATE_KEY, updated, ttl=7200)
        elif isinstance(_br()._ACTIVE_STATE_DICT, dict) and _br()._ACTIVE_QUEUE is not None:
            cache_client.set_json_state(
                _br().BATCH_REPROCESS_STATE_KEY,
                _clone_state_payload(_br()._ACTIVE_STATE_DICT, _br()._ACTIVE_QUEUE),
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

