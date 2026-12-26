# -*- coding: utf-8 -*-
"""
Quanta v3.4 Observatory — Trace Export & Postgres Episodic Memory Governance (`quanta_observatory_episodes.py`):
- Xuất gói chẩn đoán Trace (`JSONL` / `JSON` kèm KPI tổng hợp, tối đa 1.000 dòng).
- Đồng bộ an toàn 2 chiều giữa `/app/data/quanta_episodes.jsonl` và bảng `ai.quanta_episodic_memories`.
- Cung cấp CRUD quản trị Admin: liệt kê, lọc, thu hồi (revoke), khôi phục (restore), và xuất JSONL huấn luyện ONNX Router.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

logger = logging.getLogger("ai-service.observatory_episodes")

try:
    from .models import QuantaEpisodicMemoryDB
    from .quanta_v3.episodic_memory import (
        _RUNTIME_EPISODES_CACHE,
        _RUNTIME_EPISODES_LOCK,
        _atomic_write_jsonl,
        _load_runtime_episodes_sync,
        resolve_runtime_episodes_path,
        revoke_verified_episode,
    )
except ImportError:
    from src.models import QuantaEpisodicMemoryDB
    from src.quanta_v3.episodic_memory import (
        _RUNTIME_EPISODES_CACHE,
        _RUNTIME_EPISODES_LOCK,
        _atomic_write_jsonl,
        _load_runtime_episodes_sync,
        resolve_runtime_episodes_path,
        revoke_verified_episode,
    )


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _parse_iso_dt(raw: Any) -> datetime:
    s = str(raw or "").strip()
    if not s:
        return _utc_now()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except Exception:
        return _utc_now()


def _normalize_source(raw: Dict[str, Any]) -> str:
    src = str(raw.get("source") or "").strip().lower()
    if src in ("admin_fixed", "manual", "auto_verified"):
        return src
    res_status = str(raw.get("resolutionStatus") or raw.get("resolution_status") or "").strip().upper()
    if res_status == "FIXED" or raw.get("correctionNote") or raw.get("correction_note"):
        return "admin_fixed"
    return "auto_verified"


def _build_plan_summary(raw: Dict[str, Any]) -> str:
    ep_plan = raw.get("expectedPlan") or raw.get("plan_summary")
    if isinstance(ep_plan, str) and ep_plan.strip():
        return ep_plan.strip()[:2000]
    if isinstance(ep_plan, list) and ep_plan:
        try:
            return json.dumps(ep_plan, ensure_ascii=False)[:2000]
        except Exception:
            pass
    tools = raw.get("calledTools") or raw.get("called_tools") or []
    names = [str(t.get("name") if isinstance(t, dict) else t).strip() for t in tools[:8] if t]
    return " -> ".join(n for n in names if n)[:2000]


def _serialize_episode(row: QuantaEpisodicMemoryDB) -> Dict[str, Any]:
    return {
        "id": str(row.id),
        "traceId": str(row.trace_id or ""),
        "userQuery": str(row.user_query or ""),
        "domains": list(row.domains or []),
        "routeMode": str(row.route_mode or ""),
        "calledTools": list(row.called_tools or []),
        "planSummary": str(row.plan_summary or ""),
        "correctionNote": str(row.correction_note or ""),
        "status": str(row.status or "ACTIVE"),
        "source": str(row.source or "auto_verified"),
        "qualityScore": int(row.quality_score or 0),
        "usageCount": int(row.usage_count or 0),
        "createdAt": row.created_at.isoformat() if row.created_at else "",
        "updatedAt": row.updated_at.isoformat() if row.updated_at else "",
    }


def _episode_row_to_jsonl_dict(row: QuantaEpisodicMemoryDB) -> Dict[str, Any]:
    return {
        "id": str(row.id),
        "traceId": str(row.trace_id or ""),
        "source": str(row.source or "auto_verified"),
        "userQuery": str(row.user_query or ""),
        "domains": list(row.domains or []),
        "routeMode": str(row.route_mode or ""),
        "calledTools": list(row.called_tools or []),
        "planSummary": str(row.plan_summary or ""),
        "correctionNote": str(row.correction_note or ""),
        "status": str(row.status or "ACTIVE"),
        "qualityScore": int(row.quality_score or 0),
        "usageCount": int(row.usage_count or 0),
        "recordedAt": (row.created_at or _utc_now()).isoformat(),
    }


def upsert_episode_to_db(db: Session, ep: Dict[str, Any], default_status: str = "ACTIVE") -> Optional[QuantaEpisodicMemoryDB]:
    ep_id = str(ep.get("id") or "").strip()
    q = str(ep.get("userQuery") or ep.get("user_query") or ep.get("query") or "").strip()
    if not ep_id or not q:
        return None
    trace_id = str(ep.get("traceId") or ep.get("trace_id") or "").strip() or None
    existing = db.query(QuantaEpisodicMemoryDB).filter(QuantaEpisodicMemoryDB.id == ep_id).first()
    if not existing and trace_id:
        existing = db.query(QuantaEpisodicMemoryDB).filter(QuantaEpisodicMemoryDB.trace_id == trace_id).first()

    domains = list(ep.get("domains") or []) if isinstance(ep.get("domains"), list) else []
    called_tools = list(ep.get("calledTools") or ep.get("called_tools") or [])
    route_mode = str(ep.get("routeMode") or ep.get("route_mode") or "")[:50]
    plan_summary = _build_plan_summary(ep)
    note = str(ep.get("correctionNote") or ep.get("correction_note") or "")[:2000]
    source = _normalize_source(ep)
    raw_score = ep.get("qualityScore") if ep.get("qualityScore") is not None else ep.get("autoScore")
    quality_score = int(raw_score) if raw_score is not None else 90
    raw_status = str(ep.get("status") or default_status).strip().upper()
    status = raw_status if raw_status in ("ACTIVE", "REVOKED") else "ACTIVE"
    now = _utc_now()

    if existing:
        existing.user_query = q
        existing.domains = domains
        existing.route_mode = route_mode
        existing.called_tools = called_tools
        existing.plan_summary = plan_summary
        if note:
            existing.correction_note = note
        existing.source = source
        existing.quality_score = quality_score
        if ep.get("status") in ("ACTIVE", "REVOKED"):
            existing.status = status
        existing.updated_at = now
        return existing

    row = QuantaEpisodicMemoryDB(
        id=ep_id[:120],
        trace_id=trace_id[:120] if trace_id else None,
        user_query=q,
        domains=domains,
        route_mode=route_mode,
        called_tools=called_tools,
        plan_summary=plan_summary,
        correction_note=note,
        status=status,
        source=source,
        quality_score=quality_score,
        usage_count=int(ep.get("usageCount") or ep.get("usage_count") or 0),
        created_at=_parse_iso_dt(ep.get("recordedAt") or ep.get("createdAt") or ep.get("created_at")),
        updated_at=now,
    )
    db.add(row)
    return row


def sync_jsonl_episodes_to_db(db: Session, jsonl_path: Optional[Path] = None) -> int:
    """
    Khởi động an toàn (idempotent theo từng `id`/`trace_id`):
    Đồng bộ mọi ca hợp lệ còn thiếu từ file JSONL (~470 ca) vào `ai.quanta_episodic_memories`
    mà không ghi đè hay nhân đôi bản ghi đã có trong Postgres (giữ nguyên trạng thái REVOKED).
    """
    try:
        target = Path(jsonl_path) if jsonl_path else resolve_runtime_episodes_path()
        if not target.is_file():
            return 0

        existing_rows = db.query(QuantaEpisodicMemoryDB.id, QuantaEpisodicMemoryDB.trace_id).all()
        seen_ids: set[str] = {str(r[0]).strip() for r in existing_rows if r and r[0]}
        seen_traces: set[str] = {str(r[1]).strip() for r in existing_rows if r and r[1]}

        raw_items: List[Dict[str, Any]] = []
        with target.open("r", encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if not s:
                    continue
                try:
                    obj = json.loads(s)
                    if isinstance(obj, dict):
                        raw_items.append(obj)
                except Exception:
                    continue
        if not raw_items:
            return 0

        imported = 0
        for obj in raw_items:
            ep_id = str(obj.get("id") or "").strip()
            tid = str(obj.get("traceId") or obj.get("trace_id") or "").strip()
            if not ep_id or ep_id in seen_ids or (tid and tid in seen_traces):
                continue
            row = upsert_episode_to_db(db, obj, default_status="ACTIVE")
            if row is not None:
                seen_ids.add(ep_id)
                if tid:
                    seen_traces.add(tid)
                imported += 1
        if imported:
            db.commit()
            logger.info("[EPISODIC-PG] Imported %d episodes from %s into ai.quanta_episodic_memories.", imported, target)
        return imported
    except Exception as exc:
        db.rollback()
        logger.warning("[EPISODIC-PG] Startup JSONL sync warning: %s", exc)
        return 0


def _sync_db_to_jsonl_backup(db: Session) -> None:
    """Cập nhật file JSONL dự phòng an toàn (giữ lock, merge theo id bảo toàn screen/actionTypes/expectedPlan, invalidate cache)."""
    try:
        target = resolve_runtime_episodes_path()
        active_rows = (
            db.query(QuantaEpisodicMemoryDB)
            .filter(QuantaEpisodicMemoryDB.status == "ACTIVE")
            .order_by(QuantaEpisodicMemoryDB.created_at.asc())
            .all()
        )
        with _RUNTIME_EPISODES_LOCK:
            existing_by_id: Dict[str, Dict[str, Any]] = {}
            if target.is_file():
                try:
                    for line in target.read_text(encoding="utf-8").splitlines():
                        line = line.strip()
                        if not line:
                            continue
                        obj = json.loads(line)
                        if isinstance(obj, dict) and obj.get("id"):
                            existing_by_id[str(obj["id"])] = obj
                except Exception as read_exc:
                    logger.warning("[EPISODIC-PG] Existing JSONL merge read warning: %s", read_exc)

            merged: List[Dict[str, Any]] = []
            for r in active_rows[-1000:]:
                base_d = _episode_row_to_jsonl_dict(r)
                prev_d = existing_by_id.get(str(base_d.get("id") or ""))
                if isinstance(prev_d, dict):
                    for keep_k in ("screen", "actionTypes", "expectedPlan", "assistantReply"):
                        if prev_d.get(keep_k) and not base_d.get(keep_k):
                            base_d[keep_k] = prev_d[keep_k]
                merged.append(base_d)
            _atomic_write_jsonl(target, merged)
            _RUNTIME_EPISODES_CACHE["mtime"] = -1.0
    except Exception as exc:
        logger.warning("[EPISODIC-PG] Backup JSONL write warning: %s", exc)


def list_observatory_episodes(
    db: Session,
    status: Optional[str] = None,
    domain: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 40,
    offset: int = 0,
) -> Dict[str, Any]:
    active_count = db.query(func.count(QuantaEpisodicMemoryDB.id)).filter(QuantaEpisodicMemoryDB.status == "ACTIVE").scalar() or 0
    revoked_count = db.query(func.count(QuantaEpisodicMemoryDB.id)).filter(QuantaEpisodicMemoryDB.status == "REVOKED").scalar() or 0

    q = db.query(QuantaEpisodicMemoryDB)
    st_clean = str(status or "").strip().upper()
    if st_clean in ("ACTIVE", "REVOKED"):
        q = q.filter(QuantaEpisodicMemoryDB.status == st_clean)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            QuantaEpisodicMemoryDB.user_query.ilike(pat)
            | QuantaEpisodicMemoryDB.plan_summary.ilike(pat)
            | QuantaEpisodicMemoryDB.correction_note.ilike(pat)
        )

    rows = q.order_by(desc(QuantaEpisodicMemoryDB.updated_at), desc(QuantaEpisodicMemoryDB.created_at)).limit(1000).all()
    if domain and domain.strip():
        dom_f = domain.strip()
        rows = [r for r in rows if isinstance(r.domains, list) and dom_f in r.domains]

    total = len(rows)
    cap = max(1, min(100, int(limit or 40)))
    off = max(0, int(offset or 0))
    return {
        "items": [_serialize_episode(r) for r in rows[off : off + cap]],
        "total": total,
        "activeCount": int(active_count),
        "revokedCount": int(revoked_count),
    }


def set_episode_status(db: Session, episode_id: str, new_status: str) -> Dict[str, Any]:
    clean_st = str(new_status or "").strip().upper()
    if clean_st not in ("ACTIVE", "REVOKED"):
        raise ValueError("status phải là 'ACTIVE' hoặc 'REVOKED'")
    row = db.query(QuantaEpisodicMemoryDB).filter(QuantaEpisodicMemoryDB.id == episode_id).first()
    if not row:
        raise KeyError("Không tìm thấy episode_id tương ứng")
    row.status = clean_st
    row.updated_at = _utc_now()
    db.commit()
    db.refresh(row)
    if clean_st == "REVOKED":
        revoke_verified_episode(str(row.trace_id or row.id))
    _sync_db_to_jsonl_backup(db)
    return _serialize_episode(row)


def export_observatory_episodes_jsonl(
    db: Session,
    status: Optional[str] = "ACTIVE",
    domain: Optional[str] = None,
    search: Optional[str] = None,
) -> str:
    q = db.query(QuantaEpisodicMemoryDB)
    st_clean = str(status or "").strip().upper()
    if st_clean in ("ACTIVE", "REVOKED"):
        q = q.filter(QuantaEpisodicMemoryDB.status == st_clean)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            QuantaEpisodicMemoryDB.user_query.ilike(pat)
            | QuantaEpisodicMemoryDB.plan_summary.ilike(pat)
            | QuantaEpisodicMemoryDB.correction_note.ilike(pat)
        )
    rows = q.order_by(QuantaEpisodicMemoryDB.created_at.asc()).all()
    if domain and domain.strip():
        dom_f = domain.strip()
        rows = [r for r in rows if isinstance(r.domains, list) and dom_f in r.domains]
    return "\n".join(json.dumps(_episode_row_to_jsonl_dict(r), ensure_ascii=False) for r in rows) + ("\n" if rows else "")


def build_traces_export_payload(
    trace_result: Dict[str, Any],
    fmt: str = "jsonl",
    filters: Optional[Dict[str, Any]] = None,
) -> tuple[str, str, str]:
    """Trả về `(body_str, media_type, file_ext)` cho `GET /ai/observatory/traces/export`."""
    items = list(trace_result.get("items") or [])
    fmt_clean = str(fmt or "jsonl").strip().lower()
    if fmt_clean == "json":
        pass_cnt = sum(1 for x in items if x.get("verdict") == "PASS")
        suspect_cnt = sum(1 for x in items if x.get("verdict") == "SUSPECT")
        fail_cnt = sum(1 for x in items if x.get("verdict") == "FAIL")
        incident_cnt = sum(1 for x in items if x.get("incidentTriggered"))
        dislike_cnt = sum(1 for x in items if x.get("userFeedback") == "down")
        payload = {
            "exportedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "schemaVersion": "quanta-observatory-v3.4",
            "filters": filters or {},
            "summary": {
                "exportedCount": len(items),
                "totalMatched": int(trace_result.get("total") or len(items)),
                "passCount": pass_cnt,
                "suspectCount": suspect_cnt,
                "failCount": fail_cnt,
                "passRatePct": round(100.0 * pass_cnt / len(items), 1) if items else 0.0,
                "incidentCount": incident_cnt,
                "dislikeCount": dislike_cnt,
            },
            "items": items,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2), "application/json; charset=utf-8", "json"

    lines = [json.dumps(item, ensure_ascii=False) for item in items]
    body = ("\n".join(lines) + "\n") if lines else ""
    return body, "application/x-ndjson; charset=utf-8", "jsonl"
