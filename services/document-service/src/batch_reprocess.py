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
    """Quét kho giáo trình để lập hàng đợi Sửa lỗi Font & Đồng bộ RAG (chỉ cuốn lỗi/0 trang hoặc toàn kho)."""
    all_docs = db.query(doc_model).order_by(doc_model.created_at.desc()).all()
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
            or int(ev.get("broken_tokens", 0) or 0) >= 4
            or _has_vertical_type3_fragmentation(sample)
        )

        if is_broken_status or is_font_corrupted:
            priority.append(entry)
        elif clean_scope == "all":
            regular.append(entry)

    ordered = (priority + regular)[:max_docs] if clean_scope == "all" else priority[:max_docs]
    return len(all_docs), ordered


def read_batch_reprocess_status(cache_client: Any) -> Dict[str, Any]:
    """Đọc trạng thái tiến trình Sửa Font & Đồng bộ RAG kèm % tổng và tiến trình con từng giáo trình."""
    state = cache_client.get_json_state(BATCH_REPROCESS_STATE_KEY)
    if not isinstance(state, dict):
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
            "results": [],
            "items": [],
        }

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
        "items": items,
    }


def start_batch_reprocess_job(
    candidates: List[Dict[str, str]],
    scanned_total: int,
    cache_client: Any,
    session_factory: Callable[[], Any],
    reprocess_fn: Callable[..., Dict[str, Any]],
    mode: str = "unified",
    scope: str = "corrupted",
) -> Dict[str, Any]:
    """Khởi chạy worker nền sửa lỗi font + đồng bộ RAG tuần tự và cập nhật tiến trình tổng + từng file."""
    clean_mode = "rag" if mode == "rag" else ("unified" if mode == "unified" else "font")
    clean_scope = "all" if (scope == "all" or clean_mode == "rag") else "corrupted"
    with _BATCH_LOCK:
        existing = cache_client.get_json_state(BATCH_REPROCESS_STATE_KEY)
        if isinstance(existing, dict) and existing.get("running"):
            return read_batch_reprocess_status(cache_client)

        now_ts = time.time()
        if not candidates:
            done_state: Dict[str, Any] = {
                "status": "completed",
                "mode": clean_mode,
                "scope": clean_scope,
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
            "items": item_states,
        }
        cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, initial_state, ttl=7200)

    def _worker() -> None:
        state = dict(initial_state)
        items_live: List[Dict[str, Any]] = [dict(it) for it in item_states]
        state["items"] = items_live
        results: List[Dict[str, Any]] = []
        db = session_factory()
        try:
            for idx, item in enumerate(candidates):
                doc_id = item["id"]
                state["currentDocId"] = doc_id
                state["currentDocName"] = item["name"]
                state["processed"] = idx
                items_live[idx]["status"] = "running"
                items_live[idx]["progress"] = 5
                items_live[idx]["stage"] = "Đang phân tích font & vector RAG..."
                cache_client.set_json_state(BATCH_REPROCESS_STATE_KEY, state, ttl=7200)
                try:
                    try:
                        res = reprocess_fn(doc_id, db, clean_mode)
                    except TypeError:
                        res = reprocess_fn(doc_id, db)
                    chunks_cnt = int((res or {}).get("chunksCount") or (res or {}).get("chunks_count") or 0)
                    results.append({**res, "name": item["name"], "status": "success"})
                    state["repairedCount"] = int(state.get("repairedCount", 0)) + 1
                    items_live[idx]["status"] = "success"
                    items_live[idx]["progress"] = 100
                    items_live[idx]["chunksCount"] = chunks_cnt
                    items_live[idx]["stage"] = f"Đã đồng bộ {chunks_cnt} chunks RAG" if chunks_cnt else "Hoàn tất"
                except Exception as exc:
                    err_txt = str(exc)[:180]
                    results.append({"document_id": doc_id, "name": item["name"], "status": "error", "error": err_txt})
                    state["failedCount"] = int(state.get("failedCount", 0)) + 1
                    items_live[idx]["status"] = "error"
                    items_live[idx]["progress"] = 0
                    items_live[idx]["error"] = err_txt
                    items_live[idx]["stage"] = f"Lỗi: {err_txt[:90]}"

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
