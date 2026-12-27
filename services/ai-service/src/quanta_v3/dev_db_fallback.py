# -*- coding: utf-8 -*-
"""
Quanta v3.2 — Isolated Cross-Service Dev/Test DB & JSON Fallback (`dev_db_fallback.py`):
- Tập trung toàn bộ truy vấn SQL chéo DB (`AUTH_DB`, `DOCS_DB`, `EXAM_DB`, `PAYMENT_DB`,
  `SUPPORT_DB`, `ADMIN_DB`, `RAG_DB`) và đọc file JSON social (`QGROUPS_PATH`, `FORUM_POSTS_PATH`)
  vào một mô-đun duy nhất.
- Mặc định TẮT (`False`) khi chạy trong Docker (`/.dockerenv`) và BẬT (`True`) khi chạy
  unit test / dev đơn lẻ ngoài Docker; điều khiển tường minh qua `QUANTA_ALLOW_CROSS_DB_FALLBACK`.
- Các hàm đều nhận hook tùy chọn (`db_query_fn`, `has_store_fn`, `read_social_fn`) để giữ
  tương thích 100% với các test dùng `mock.patch.object(..., "db_query")`.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple


def is_cross_db_fallback_allowed() -> bool:
    """Cho phép đọc DB/JSON chéo service hay không (`0` trong Docker chuẩn, `1` ở dev/test)."""
    raw = os.getenv("QUANTA_ALLOW_CROSS_DB_FALLBACK", "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return not os.path.exists("/.dockerenv")


def _common():
    try:
        from .executors import common as _c
    except ImportError:
        try:
            from src.quanta_v3.executors import common as _c
        except ImportError:
            from quanta_v3.executors import common as _c
    return _c


def _resolve_fns(
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
) -> Tuple[Callable[..., List[Dict[str, Any]]], Callable[[str], bool], Any]:
    c = _common()
    return db_query_fn or c.db_query, has_store_fn or c.has_backing_store, c


def fallback_read_system_master_config(
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {}
    dq, _, c = _resolve_fns(db_query_fn, None)
    try:
        rows = dq(
            c.ADMIN_DB,
            "SELECT value FROM admin_configs WHERE key = ? LIMIT 1",
            ("system_master_config",),
            search_path="admin,public",
        )
        if rows and rows[0].get("value"):
            raw = rows[0]["value"]
            parsed = json.loads(raw) if isinstance(raw, str) else raw
            return parsed if isinstance(parsed, dict) else {}
    except Exception:
        pass
    return {}


def fallback_resolve_auth_user(
    candidates: List[str],
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
) -> Optional[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return None
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if not hs(c.AUTH_DB):
        return None
    for cand in candidates:
        clean = str(cand or "").strip()
        if not clean or clean == "guest-copilot":
            continue
        rows = dq(
            c.AUTH_DB,
            "SELECT id, email, full_name, academic_title, staff_id, academic_position, "
            "university, faculty, department, phone_number, office_room, primary_subjects, "
            "research_interests, bio, role, avatar_url, plan_tier, plan_expires_at "
            "FROM users WHERE id = ? OR LOWER(email) = LOWER(?) LIMIT 1",
            (clean, clean),
            search_path="auth,public",
        )
        if rows:
            return dict(rows[0])
    return None


def fallback_list_auth_users(
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if not hs(c.AUTH_DB):
        return []
    return dq(
        c.AUTH_DB,
        "SELECT id, email, full_name, academic_title, faculty, department, university, role FROM users",
        (),
        search_path="auth,public",
    )


def fallback_token_overrides(
    lookup_keys: List[str],
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed() or not lookup_keys:
        return {}
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if not hs(c.ADMIN_DB):
        return {}
    ph = ",".join("?" for _ in lookup_keys)
    rows = dq(
        c.ADMIN_DB,
        f"SELECT custom_limit, bonus_tokens, reset_offset_tokens FROM user_token_overrides WHERE user_id IN ({ph}) LIMIT 1",
        tuple(lookup_keys),
        search_path="admin,public",
    )
    if not rows:
        return {}
    ov = rows[0]
    return {
        "found": True,
        "customLimit": int(ov["custom_limit"]) if ov.get("custom_limit") is not None else None,
        "bonusTokens": int(ov.get("bonus_tokens") or 0),
        "resetOffsetTokens": int(ov.get("reset_offset_tokens") or 0),
    }


def fallback_rag_used_tokens(
    lookup_keys: List[str],
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
) -> int:
    if not is_cross_db_fallback_allowed() or not lookup_keys:
        return 0
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    rag_db = getattr(c, "RAG_DB", os.path.join(str(c.SERVICES_ROOT), "rag-service", "data", "rag.db"))
    if not hs(rag_db):
        return 0
    ph = ",".join("?" for _ in lookup_keys)
    rows = dq(
        rag_db,
        f"SELECT COALESCE(SUM(used_tokens), 0) AS u FROM usage_quotas WHERE user_id IN ({ph})",
        tuple(lookup_keys),
        search_path="rag,public",
    )
    return int((rows[0].get("u") if rows else 0) or 0)


def fallback_payment_plans(
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if not hs(c.PAYMENT_DB):
        return []
    rows = dq(
        c.PAYMENT_DB,
        "SELECT id, code, name, price_vnd, duration_days, max_documents, max_questions_month, "
        "max_exams_month, token_limit, allow_qti_export, allow_full_bloom, features_json, is_popular "
        "FROM plans WHERE is_active = 1 ORDER BY price_vnd ASC",
        (),
        search_path="payments,public",
    )
    for r in rows:
        raw_f = r.get("features_json")
        if isinstance(raw_f, str) and raw_f.strip():
            try:
                r["features"] = json.loads(raw_f)
            except Exception:
                r["features"] = []
    return rows


def fallback_payment_orders(
    uid: str,
    email: str,
    status_filter: str = "",
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if not hs(c.PAYMENT_DB):
        return []
    sql = (
        "SELECT id, order_code, plan_id, plan_code, plan_name, amount_vnd, original_amount_vnd, "
        "discount_percent, voucher_code, payment_method, status, qr_url, created_at, expires_at "
        "FROM orders WHERE ((? != '' AND LOWER(user_email) = ?) OR (? != '' AND user_id = ?))"
    )
    params: List[Any] = [email, email, uid, uid]
    if status_filter:
        sql += " AND UPPER(status) = ?"
        params.append(status_filter.upper())
    sql += " ORDER BY created_at DESC LIMIT 20"
    return dq(c.PAYMENT_DB, sql, tuple(params), search_path="payments,public")


def fallback_payment_subscription_and_limits(
    lookup_keys: List[str],
    base_plan_code: str = "FREE",
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed() or not lookup_keys:
        return {}
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if not hs(c.PAYMENT_DB):
        return {}
    tier_limits: Dict[str, int] = {}
    plan_code = base_plan_code or "FREE"
    plan_name = ""
    for pd in dq(c.PAYMENT_DB, "SELECT * FROM plans", (), search_path="payments,public"):
        pcode = str(pd.get("code") or "FREE").strip().upper()
        if pcode in ("PRO", "STANDARD"):
            pcode = "PRO_MONTH"
        if pd.get("token_limit") is not None and int(pd["token_limit"]) >= 0:
            tier_limits[pcode] = int(pd["token_limit"])
        if pcode == plan_code and pd.get("name"):
            plan_name = str(pd["name"])

    ph = ",".join("?" for _ in lookup_keys)
    subs = dq(
        c.PAYMENT_DB,
        f"SELECT s.id, s.plan_id, s.plan_code, s.status, s.starts_at, s.expires_at, "
        f"p.name AS plan_name, p.token_limit AS plan_token_limit "
        f"FROM subscriptions s LEFT JOIN plans p ON s.plan_id = p.id OR UPPER(s.plan_code) = UPPER(p.code) "
        f"WHERE s.user_id IN ({ph}) AND s.status = 'active' ORDER BY s.created_at DESC LIMIT 10",
        tuple(lookup_keys),
        search_path="payments,public",
    )
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    active_sub: Optional[Dict[str, Any]] = None
    for cand in subs:
        exp_raw = cand.get("expires_at")
        valid = True
        if exp_raw:
            exp_dt: Optional[datetime] = None
            if isinstance(exp_raw, datetime):
                exp_dt = exp_raw.astimezone(timezone.utc).replace(tzinfo=None) if exp_raw.tzinfo else exp_raw
            else:
                exp_s = str(exp_raw).strip()
                if exp_s:
                    try:
                        pdt = datetime.fromisoformat(exp_s.replace("Z", "+00:00"))
                        exp_dt = pdt.astimezone(timezone.utc).replace(tzinfo=None) if pdt.tzinfo else pdt
                    except ValueError:
                        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                            try:
                                exp_dt = datetime.strptime(exp_s[:19], fmt)
                                break
                            except ValueError:
                                continue
            if exp_dt is not None and now_naive > exp_dt:
                valid = False
        if valid:
            active_sub = cand
            break

    quotas = dq(
        c.PAYMENT_DB,
        f"SELECT plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date "
        f"FROM user_quotas WHERE user_id IN ({ph}) LIMIT 1",
        tuple(lookup_keys),
        search_path="payments,public",
    )
    if active_sub:
        pcode = str(active_sub.get("plan_code") or plan_code).strip().upper()
        if pcode in ("PRO", "STANDARD"):
            pcode = "PRO_MONTH"
        plan_code = pcode
        plan_name = str(active_sub.get("plan_name") or plan_name)
        if active_sub.get("plan_token_limit") is not None and int(active_sub["plan_token_limit"]) >= 0:
            tier_limits[plan_code] = int(active_sub["plan_token_limit"])

    return {
        "plan_code": plan_code,
        "plan_name": plan_name,
        "tier_limits": tier_limits,
        "subscription": active_sub or {},
        "quota": quotas[0] if quotas else {},
    }


def fallback_list_documents(
    *,
    columns: str = "id, user_id, name, total_pages, chapters_count, status, progress, is_shared, author_name",
    limit: Optional[int] = None,
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
    require_store: bool = False,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if require_store and not hs(c.DOCS_DB):
        return []
    sql = f"SELECT {columns} FROM documents ORDER BY is_shared DESC, id DESC"
    if limit is not None:
        sql += f" LIMIT {int(limit)}"
    return dq(c.DOCS_DB, sql, (), search_path="documents,public")


def fallback_get_documents_by_ids(
    doc_ids: List[str],
    columns: str = "id, user_id, name, is_shared",
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
    require_store: bool = True,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed() or not doc_ids:
        return []
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if require_store and not hs(c.DOCS_DB):
        return []
    ph = ",".join("?" for _ in doc_ids)
    return dq(c.DOCS_DB, f"SELECT {columns} FROM documents WHERE id IN ({ph})", tuple(doc_ids), search_path="documents,public")


def fallback_doc_chapters(
    doc_id: Optional[str] = None,
    limit: Optional[int] = None,
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
    require_store: bool = False,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if require_store and not hs(c.DOCS_DB):
        return []
    if doc_id:
        sql = "SELECT document_id, chapter_index, title, page_start, page_end FROM document_chapters WHERE document_id = ? ORDER BY chapter_index ASC"
        if limit:
            sql += f" LIMIT {int(limit)}"
        return dq(c.DOCS_DB, sql, (doc_id,), search_path="documents,public")
    return dq(c.DOCS_DB, "SELECT document_id, title FROM document_chapters ORDER BY document_id, chapter_index", (), search_path="documents,public")


def fallback_query_doc_chunks(
    sql: str,
    params: Tuple[Any, ...] = (),
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
    require_store: bool = False,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if require_store and not hs(c.DOCS_DB):
        return []
    return dq(c.DOCS_DB, sql, params, search_path="documents,public")


def fallback_query_exams(
    sql: str,
    params: Tuple[Any, ...] = (),
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
    require_store: bool = False,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if require_store and not hs(c.EXAM_DB):
        return []
    return dq(c.EXAM_DB, sql, params, search_path="exams,public")


def fallback_query_support_tickets(
    uid: str,
    email: str,
    limit: int,
    db_query_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    has_store_fn: Optional[Callable[[str], bool]] = None,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    dq, hs, c = _resolve_fns(db_query_fn, has_store_fn)
    if not hs(c.SUPPORT_DB):
        return []
    return dq(
        c.SUPPORT_DB,
        "SELECT ticket_code, category, priority, status, subject, created_at FROM support_tickets "
        "WHERE (? != '' AND LOWER(user_email) = ?) OR (? != '' AND user_id = ?) "
        "ORDER BY created_at DESC LIMIT ?",
        (email, email, uid, uid, limit),
        search_path="support,public",
    )


def fallback_read_social_store(
    path: str,
    read_social_fn: Optional[Callable[[str], List[Dict[str, Any]]]] = None,
) -> List[Dict[str, Any]]:
    if not is_cross_db_fallback_allowed():
        return []
    fn = read_social_fn or _common().read_social_store_sync
    return fn(path)
