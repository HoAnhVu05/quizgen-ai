# -*- coding: utf-8 -*-
"""
Đợt C2 — Shared Helpers cho Lineage & Near-Duplicate Detection:
1. `parse_similar_meta` — đọc JSON metadata ứng viên gần giống.
2. `resolve_scope_user_ids` — phân giải danh sách `user_id` tương đương theo email (tách biệt staff/student).
3. `count_distinct_user_lineages` — đếm quota theo `COUNT(DISTINCT COALESCE(lineage_id, id))`.
4. `promote_healthy_sibling` — tự nâng bản `ready` cao nhất cùng dây khi bản active bị xóa/cách ly.
5. `find_best_similar_document` — quét Containment / Jaccard / SimHash v2 (kèm backfill nhẹ).
6. `group_documents_by_lineage` — gom các phiên bản cùng `lineage_id` thành 1 thẻ đại diện.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

try:
    from ..models import DocumentChunkDB, DocumentDB
    from ..text_fingerprint import build_text_fingerprint, compare_text_fingerprints
except ImportError:
    from models import DocumentChunkDB, DocumentDB
    from text_fingerprint import build_text_fingerprint, compare_text_fingerprints

logger = logging.getLogger("quizgen.lineage_dedup")

EXCLUDED_QUOTA_STATUSES = (
    "error",
    "cancelled",
    "awaiting_ocr_confirm",
    "awaiting_lineage_confirm",
    "quarantined",
    "rejected_final",
)
PENDING_SIBLING_STATUSES = (
    "uploading",
    "screening",
    "extracting",
    "embedding",
    "awaiting_ocr_confirm",
    "awaiting_lineage_confirm",
    "error",
)
STAFF_ROLES = {"admin", "super_admin", "head_of_department"}


def parse_similar_meta(raw_json: Any) -> Optional[Dict[str, Any]]:
    if not raw_json or not isinstance(raw_json, str):
        return None
    try:
        parsed = json.loads(raw_json)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def resolve_scope_user_ids(
    eff_uid: Optional[str],
    lookup_email: Optional[str],
    role_l: str,
    auth_db_path: str,
) -> List[str]:
    """Phân giải danh sách `user_id` tương đương theo email (tuyệt đối không gộp staff vào student)."""
    uids: List[str] = [eff_uid] if eff_uid else []
    is_student_scope = role_l == "student" or str(eff_uid or "").endswith("__stu")
    if lookup_email and not is_student_scope and auth_db_path:
        conn = None
        try:
            repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
            if repo_root not in sys.path:
                sys.path.insert(0, repo_root)
            from shared.db_compat import open_db_connection
            conn = open_db_connection(auth_db_path, search_path="auth,public", readonly=True, timeout=3.0)
            if conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, role FROM users WHERE LOWER(email) = LOWER(?)", (lookup_email.strip().lower(),))
                row = cursor.fetchone()
                if row and row[0] and str(row[1] or "").lower() != "student" and row[0] not in uids:
                    uids.append(str(row[0]))
        except Exception as exc:
            logger.debug("[LineageDedup] Email scope lookup skipped: %s", exc)
        finally:
            if conn:
                conn.close()
    return [u for u in dict.fromkeys(uids) if u and isinstance(u, str)]


def count_distinct_user_lineages(
    db: Session,
    user_ids: Sequence[str],
    exclude_doc_id: Optional[str] = None,
) -> int:
    """Đếm số Đời sách (`COUNT(DISTINCT COALESCE(lineage_id, id))`) để thêm v2/v3 không ăn slot sách."""
    clean_uids = [u for u in dict.fromkeys(user_ids) if u]
    if not clean_uids:
        return 0
    q = db.query(func.count(func.distinct(func.coalesce(DocumentDB.lineage_id, DocumentDB.id)))).filter(
        DocumentDB.user_id.in_(clean_uids),
        ~DocumentDB.status.in_(EXCLUDED_QUOTA_STATUSES),
    )
    if exclude_doc_id:
        q = q.filter(DocumentDB.id != exclude_doc_id)
    val = q.scalar()
    return int(val or 0)


def promote_healthy_sibling(
    db: Session,
    doc: DocumentDB,
    now_utc: Optional[datetime] = None,
) -> Optional[DocumentDB]:
    """Khi bản `is_active_version == 1` bị xóa/cách ly/từ chối, tự nâng bản `ready` cao nhất cùng dây."""
    eff_lineage = getattr(doc, "lineage_id", None) or doc.id
    if not eff_lineage:
        return None
    ts = now_utc or datetime.now(timezone.utc).replace(tzinfo=None)
    siblings = (
        db.query(DocumentDB)
        .filter(
            or_(DocumentDB.lineage_id == eff_lineage, DocumentDB.id == eff_lineage),
            DocumentDB.id != doc.id,
        )
        .all()
    )
    ready_sibs = [s for s in siblings if str(getattr(s, "status", "") or "").lower() == "ready"]
    if not ready_sibs:
        return None
    ready_sibs.sort(
        key=lambda s: (
            int(getattr(s, "version_number", 1) or 1),
            getattr(s, "created_at", None) or datetime.min,
        ),
        reverse=True,
    )
    winner = ready_sibs[0]
    for s in siblings:
        s.is_active_version = 1 if s.id == winner.id else 0
        s.updated_at = ts
    return winner


def _try_backfill_fingerprint(db: Session, row: DocumentDB) -> Optional[Dict[str, str]]:
    """Backfill nhẹ `text_simhash`/`text_shingles` từ `document_chunks` cho sách `ready` cũ chưa có dấu vân tay."""
    try:
        chunks = (
            db.query(DocumentChunkDB.text_snippet)
            .filter(DocumentChunkDB.document_id == row.id)
            .order_by(DocumentChunkDB.page_number.asc())
            .limit(120)
            .all()
        )
        joined = "\n".join(str(c[0] or "") for c in chunks if c and c[0])
        if not joined.strip():
            return None
        fp = build_text_fingerprint(joined)
        if fp.get("simhash") and fp.get("shingles"):
            row.text_simhash = fp["simhash"]
            row.text_shingles = fp["shingles"]
            db.commit()
            return fp
    except Exception as exc:
        db.rollback()
        logger.debug("[LineageDedup] Backfill fingerprint skipped for %s: %s", row.id, exc)
    return None


def find_best_similar_document(
    db: Session,
    *,
    document_id: str,
    text_fp: Dict[str, str],
    user_id: str,
    user_email: Optional[str],
    user_role: str,
    cur_lineage: Optional[str],
    sim_thr: float,
    sh_thr: float,
    cont_thr: float,
    auth_db_path: str,
    new_page_count: int,
) -> Optional[Dict[str, Any]]:
    """Quét toàn bộ sách `ready` trong phạm vi sở hữu + thư viện chung, chọn ứng viên tương đồng cao nhất."""
    if not text_fp.get("simhash") or not text_fp.get("shingles"):
        return None
    role_l = (user_role or "").strip().lower()
    scope_uids = resolve_scope_user_ids(user_id, user_email, role_l, auth_db_path)
    scope_uid_set: Set[str] = set(scope_uids)
    is_staff = role_l in STAFF_ROLES

    filters = [
        DocumentDB.id != document_id,
        DocumentDB.status == "ready",
    ]
    if scope_uids:
        filters.append(
            or_(
                DocumentDB.user_id.in_(scope_uids),
                DocumentDB.is_shared == 1,
                DocumentDB.sharing_scope == "public",
            )
        )
    else:
        filters.append(or_(DocumentDB.is_shared == 1, DocumentDB.sharing_scope == "public"))

    candidates = db.query(DocumentDB).filter(*filters).all()
    best_row: Optional[DocumentDB] = None
    best_metrics: Optional[Dict[str, Any]] = None
    best_key = (-1.0, -1, -1)

    for c_row in candidates:
        c_lineage = getattr(c_row, "lineage_id", None) or c_row.id
        if cur_lineage and cur_lineage != document_id and c_lineage == cur_lineage:
            continue
        c_sim = str(getattr(c_row, "text_simhash", "") or "")
        c_sh = str(getattr(c_row, "text_shingles", "") or "")
        if not c_sim or not c_sh:
            bf = _try_backfill_fingerprint(db, c_row)
            if not bf:
                continue
            c_sim = bf["simhash"]
            c_sh = bf["shingles"]

        cmp_res = compare_text_fingerprints(
            text_fp,
            {"simhash": c_sim, "shingles": c_sh},
            simhash_threshold_pct=sim_thr,
            shingle_threshold_pct=sh_thr,
            containment_threshold_pct=cont_thr,
        )
        if not cmp_res["matched"]:
            continue
        rank_key = (
            float(cmp_res["effective_similarity_pct"]),
            1 if int(getattr(c_row, "is_active_version", 0) or 0) == 1 else 0,
            int(getattr(c_row, "version_number", 1) or 1),
        )
        if rank_key > best_key:
            best_key = rank_key
            best_row = c_row
            best_metrics = cmp_res

    if not best_row or not best_metrics:
        return None

    matched_lineage = getattr(best_row, "lineage_id", None) or best_row.id
    lin_sibs = (
        db.query(DocumentDB.version_number)
        .filter(or_(DocumentDB.lineage_id == matched_lineage, DocumentDB.id == matched_lineage))
        .all()
    )
    max_ver = max([int(v[0] or 1) for v in lin_sibs] + [int(getattr(best_row, "version_number", 1) or 1)])
    is_same_owner = bool(best_row.user_id in scope_uid_set or is_staff)
    return {
        "matchedDocId": best_row.id,
        "matchedDocName": best_row.name or best_row.id,
        "matchedLineageId": matched_lineage,
        "matchedVersionNumber": int(getattr(best_row, "version_number", 1) or 1),
        "nextVersionNumber": max_ver + 1,
        "similarityPct": float(best_metrics["effective_similarity_pct"]),
        "containmentPct": float(best_metrics["containment_pct"]),
        "jaccardPct": float(best_metrics["jaccard_pct"]),
        "simhashPct": float(best_metrics["simhash_pct"]),
        "matchedPageCount": int(best_row.total_pages or 0),
        "newPageCount": int(new_page_count or 0),
        "isSameOwner": is_same_owner,
        "matchedIsShared": bool(getattr(best_row, "is_shared", 0)),
    }


def group_documents_by_lineage(
    docs: Sequence[DocumentDB],
    serialize_doc_fn: Callable[[DocumentDB], Dict[str, Any]],
    parse_ocr_meta_fn: Callable[[Any], Optional[Dict[str, Any]]],
    get_live_progress_fn: Optional[Callable[[DocumentDB], int]] = None,
    get_live_meta_fn: Optional[Callable[[DocumentDB], Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Gom các phiên bản cùng `lineage_id` thành 1 thẻ đại diện kèm `versionCount`, `readyVersionCount`, `sharedVersionCount` & `pendingVersions`."""
    groups: Dict[str, List[DocumentDB]] = {}
    for d in docs:
        eff_lin = getattr(d, "lineage_id", None) or d.id
        groups.setdefault(eff_lin, []).append(d)

    def _rep_score(item: DocumentDB):
        is_ready = 1 if str(getattr(item, "status", "") or "").lower() == "ready" else 0
        is_active = 1 if int(getattr(item, "is_active_version", 0) or 0) == 1 else 0
        ver = int(getattr(item, "version_number", 1) or 1)
        ts = getattr(item, "created_at", None) or datetime.min
        return (is_active and is_ready, is_ready, ver, ts)

    def _is_public_ready(item: DocumentDB) -> bool:
        st = str(getattr(item, "status", "") or "").lower()
        scope = str(getattr(item, "sharing_scope", "private") or "private").strip().lower()
        return st == "ready" and bool(getattr(item, "is_shared", 0)) and scope != "private"

    results: List[tuple[datetime, Dict[str, Any]]] = []
    for _lin, items in groups.items():
        rep = max(items, key=_rep_score)
        max_ver = max(int(getattr(x, "version_number", 1) or 1) for x in items)
        newest_ts = max((getattr(x, "created_at", None) or datetime.min) for x in items)
        ready_count = sum(1 for x in items if str(getattr(x, "status", "") or "").lower() == "ready")
        shared_count = sum(1 for x in items if _is_public_ready(x))
        pending_candidates = sorted(
            [
                x for x in items
                if x.id != rep.id and str(getattr(x, "status", "") or "").lower() in PENDING_SIBLING_STATUSES
            ],
            key=lambda x: (int(getattr(x, "version_number", 1) or 1), getattr(x, "created_at", None) or datetime.min),
            reverse=True,
        )
        pending_versions: List[Dict[str, Any]] = []
        for p_doc in pending_candidates:
            live_meta = get_live_meta_fn(p_doc) if get_live_meta_fn else {}
            if not isinstance(live_meta, dict):
                live_meta = {}
            p_prog = int(
                live_meta.get("progress")
                if live_meta.get("progress") is not None
                else (get_live_progress_fn(p_doc) if get_live_progress_fn else int(p_doc.progress or 0))
            )
            pending_versions.append({
                "id": p_doc.id,
                "name": p_doc.name,
                "versionNumber": int(getattr(p_doc, "version_number", 1) or 1),
                "status": p_doc.status,
                "progress": p_prog,
                "stage": str(live_meta.get("stage") or ""),
                "statusDetail": str(live_meta.get("statusDetail") or ""),
                "errorMessage": getattr(p_doc, "error_message", None),
                "similarMeta": parse_similar_meta(getattr(p_doc, "similar_meta_json", None)),
                "ocrMeta": parse_ocr_meta_fn(getattr(p_doc, "ocr_meta_json", None)),
                "uploadedAt": p_doc.created_at.strftime("%d/%m/%Y, %H:%M") if p_doc.created_at else "Hôm nay",
            })
        payload = serialize_doc_fn(rep)
        payload["versionCount"] = len(items)
        payload["readyVersionCount"] = ready_count
        payload["sharedVersionCount"] = shared_count
        payload["latestVersionNumber"] = max_ver
        payload["pendingVersions"] = pending_versions
        payload["pendingVersion"] = pending_versions[0] if pending_versions else None
        results.append((newest_ts, payload))

    results.sort(key=lambda pair: pair[0], reverse=True)
    return [pair[1] for pair in results]
