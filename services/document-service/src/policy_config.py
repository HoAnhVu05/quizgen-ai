# -*- coding: utf-8 -*-
"""
Trình đọc chính sách Upload & Kiểm duyệt trực tiếp từ cấu hình Quản trị viên (admin.db / admin.admin_configs).
Đảm bảo mọi thông số Admin cấu hình theo từng gói (Free/PRO/Enterprise) và ngưỡng kiểm duyệt
(PDF pages, Quarantine max, SimHash/Shingle %, Strike Cooldown/Auto-Lock) đều được thực thi 100%.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from typing import Any, Dict

try:
    from .storage_helpers import ADMIN_DB_PATH, PAYMENT_DB_PATH
except ImportError:
    from storage_helpers import ADMIN_DB_PATH, PAYMENT_DB_PATH

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))

DEFAULT_UPLOAD_POLICY: Dict[str, Any] = {
    "tiers": {
        "free": {
            "max_mb": 15,
            "max_docs": 3,
            "burst_2m": 3,
            "hourly": 10,
        },
        "pro": {
            "max_mb": 50,
            "max_docs": 999999,
            "burst_2m": 5,
            "hourly": 25,
        },
        "enterprise": {
            "max_mb": 100,
            "max_docs": 999999,
            "burst_2m": 15,
            "hourly": 100,
        },
    },
    "moderation": {
        "max_pdf_pages": 2000,
        "max_quarantined_files": 10,
        "simhash_threshold_pct": 85,
        "shingle_threshold_pct": 75,
        "strike_points_low": 1,
        "strike_points_high": 3,
        "strike_points_critical": 5,
        "cooldown_strike_points": 3,
        "cooldown_minutes": 30,
        "lock_strike_points": 5,
        "lock_hours": 24,
    },
}

_CACHE_LOCK = threading.Lock()
_POLICY_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_POLICY_TTL_SECONDS = float(os.getenv("UPLOAD_POLICY_CACHE_TTL", "1.0"))


def clear_policy_cache() -> None:
    with _CACHE_LOCK:
        _POLICY_CACHE["ts"] = 0.0
        _POLICY_CACHE["data"] = None


def _clamp_int(val: Any, default_val: int, min_val: int, max_val: int) -> int:
    try:
        num = int(val)
    except (TypeError, ValueError):
        return default_val
    return max(min_val, min(max_val, num))


def _default_tier_values(tier_key: str) -> Dict[str, int]:
    low = (tier_key or "free").strip().lower()
    if low in DEFAULT_UPLOAD_POLICY["tiers"]:
        return dict(DEFAULT_UPLOAD_POLICY["tiers"][low])
    if "enterprise" in low:
        return dict(DEFAULT_UPLOAD_POLICY["tiers"]["enterprise"])
    return dict(DEFAULT_UPLOAD_POLICY["tiers"]["pro"])


def _normalize_policy(raw_policy: Any) -> Dict[str, Any]:
    out = {
        "tiers": {k: dict(v) for k, v in DEFAULT_UPLOAD_POLICY["tiers"].items()},
        "moderation": dict(DEFAULT_UPLOAD_POLICY["moderation"]),
    }
    if not isinstance(raw_policy, dict):
        return out

    raw_tiers = raw_policy.get("tiers")
    if isinstance(raw_tiers, dict):
        keys = list(DEFAULT_UPLOAD_POLICY["tiers"].keys())
        for raw_k in raw_tiers.keys():
            if isinstance(raw_k, str):
                ck = raw_k.strip()
                if ck and ck not in keys:
                    keys.append(ck)
        for k in keys:
            d = _default_tier_values(k)
            t = raw_tiers.get(k)
            if isinstance(t, dict):
                out["tiers"][k] = {
                    "max_mb": _clamp_int(t.get("max_mb"), d["max_mb"], 1, 500),
                    "max_docs": _clamp_int(t.get("max_docs"), d["max_docs"], 1, 999999),
                    "burst_2m": _clamp_int(t.get("burst_2m"), d["burst_2m"], 1, 200),
                    "hourly": _clamp_int(t.get("hourly"), d["hourly"], 1, 2000),
                }

    raw_mod = raw_policy.get("moderation")
    m_def = DEFAULT_UPLOAD_POLICY["moderation"]
    if isinstance(raw_mod, dict):
        out["moderation"] = {
            "max_pdf_pages": _clamp_int(raw_mod.get("max_pdf_pages"), m_def["max_pdf_pages"], 50, 10000),
            "max_quarantined_files": _clamp_int(raw_mod.get("max_quarantined_files"), m_def["max_quarantined_files"], 1, 100),
            "simhash_threshold_pct": _clamp_int(raw_mod.get("simhash_threshold_pct"), m_def["simhash_threshold_pct"], 50, 99),
            "shingle_threshold_pct": _clamp_int(raw_mod.get("shingle_threshold_pct"), m_def["shingle_threshold_pct"], 50, 99),
            "strike_points_low": _clamp_int(raw_mod.get("strike_points_low"), m_def["strike_points_low"], 1, 20),
            "strike_points_high": _clamp_int(raw_mod.get("strike_points_high"), m_def["strike_points_high"], 1, 20),
            "strike_points_critical": _clamp_int(raw_mod.get("strike_points_critical"), m_def["strike_points_critical"], 1, 20),
            "cooldown_strike_points": _clamp_int(raw_mod.get("cooldown_strike_points"), m_def["cooldown_strike_points"], 1, 20),
            "cooldown_minutes": _clamp_int(raw_mod.get("cooldown_minutes"), m_def["cooldown_minutes"], 1, 1440),
            "lock_strike_points": _clamp_int(raw_mod.get("lock_strike_points"), m_def["lock_strike_points"], 2, 30),
            "lock_hours": _clamp_int(raw_mod.get("lock_hours"), m_def["lock_hours"], 1, 720),
        }
        if out["moderation"]["lock_strike_points"] < out["moderation"]["cooldown_strike_points"]:
            out["moderation"]["lock_strike_points"] = out["moderation"]["cooldown_strike_points"] + 1
    return out


def load_upload_policy(force_refresh: bool = False) -> Dict[str, Any]:
    now = time.monotonic()
    if not force_refresh and _POLICY_TTL_SECONDS > 0:
        with _CACHE_LOCK:
            cached = _POLICY_CACHE.get("data")
            if cached is not None and (now - float(_POLICY_CACHE.get("ts") or 0.0)) < _POLICY_TTL_SECONDS:
                return cached

    policy = _normalize_policy(None)
    try:
        if _REPO_ROOT not in sys.path:
            sys.path.insert(0, _REPO_ROOT)
        from shared.db_compat import open_db_connection

        conn = open_db_connection(ADMIN_DB_PATH, search_path="admin,public", readonly=True, timeout=2.0)
        if conn:
            try:
                row = conn.execute(
                    "SELECT value FROM admin_configs WHERE key = ?",
                    ("system_master_config",),
                ).fetchone()
                if row and row[0]:
                    cfg = json.loads(row[0])
                    if isinstance(cfg, dict):
                        if isinstance(cfg.get("upload_policy"), dict):
                            policy = _normalize_policy(cfg["upload_policy"])
                        elif cfg.get("max_upload_mb") is not None:
                            policy["tiers"]["pro"]["max_mb"] = _clamp_int(cfg.get("max_upload_mb"), 50, 1, 500)
            finally:
                conn.close()
    except Exception:
        pass

    with _CACHE_LOCK:
        _POLICY_CACHE["ts"] = now
        _POLICY_CACHE["data"] = policy
    return policy


def normalize_tier_key(plan_tier: str) -> str:
    t = (plan_tier or "FREE").strip().upper()
    if t == "FREE":
        return "free"
    if t == "ENTERPRISE":
        return "enterprise"
    if t in ("PRO", "PRO_MONTH", "PRO_YEAR", "STANDARD"):
        return "pro"
    return t


def _lookup_plan_from_payments(plan_tier: str) -> Dict[str, Any]:
    code_upper = (plan_tier or "").strip().upper()
    if not code_upper:
        return {}
    try:
        if _REPO_ROOT not in sys.path:
            sys.path.insert(0, _REPO_ROOT)
        from shared.db_compat import open_db_connection

        conn = open_db_connection(PAYMENT_DB_PATH, search_path="payments,public", readonly=True, timeout=2.0)
        if not conn:
            return {}
        try:
            row = conn.execute(
                """SELECT code, price_vnd, max_documents, max_upload_mb, upload_burst_2m, upload_hourly
                   FROM plans WHERE UPPER(code) = ? LIMIT 1""",
                (code_upper,),
            ).fetchone()
            if not row:
                return {}
            return {
                "code": str(row[0] or code_upper).strip().upper(),
                "price_vnd": int(row[1] or 0),
                "max_documents": row[2],
                "max_upload_mb": row[3],
                "upload_burst_2m": row[4],
                "upload_hourly": row[5],
            }
        finally:
            conn.close()
    except Exception:
        return {}


def get_tier_policy(plan_tier: str, role: str = "") -> Dict[str, int]:
    policy = load_upload_policy()
    role_l = (role or "").strip().lower()
    if role_l in ("admin", "head_of_department"):
        ent = dict(policy["tiers"]["enterprise"])
        ent["max_docs"] = 999999
        return ent

    raw_code = (plan_tier or "FREE").strip()
    code_upper = raw_code.upper()
    tiers = policy["tiers"]
    exact_tier = tiers.get(code_upper) or tiers.get(raw_code.lower()) or tiers.get(raw_code)
    tier_key = normalize_tier_key(raw_code)
    plan_row = _lookup_plan_from_payments(code_upper)

    # Ưu tiên Single Source of Truth từ payments.plans nếu gói đã được cấu hình trong Quản lý Gói cước
    if plan_row:
        base_def = (
            dict(exact_tier)
            if isinstance(exact_tier, dict)
            else (dict(tiers["enterprise"]) if int(plan_row.get("price_vnd") or 0) >= 500000 else dict(tiers.get(tier_key, tiers["pro"])))
        )
        if plan_row.get("max_documents") is not None:
            base_def["max_docs"] = _clamp_int(plan_row["max_documents"], base_def["max_docs"], 1, 999999)
        if plan_row.get("max_upload_mb") is not None:
            base_def["max_mb"] = _clamp_int(plan_row["max_upload_mb"], base_def["max_mb"], 1, 500)
        if plan_row.get("upload_burst_2m") is not None:
            base_def["burst_2m"] = _clamp_int(plan_row["upload_burst_2m"], base_def["burst_2m"], 1, 200)
        if plan_row.get("upload_hourly") is not None:
            base_def["hourly"] = _clamp_int(plan_row["upload_hourly"], base_def["hourly"], 1, 2000)
        return base_def

    if isinstance(exact_tier, dict):
        return dict(exact_tier)

    if tier_key in tiers:
        return dict(tiers[tier_key])
    # Fallback an toàn cho gói trả phí mới nếu chưa đồng bộ cấu hình
    return dict(tiers["pro"] if code_upper not in ("", "FREE") else tiers["free"])


def get_moderation_policy() -> Dict[str, int]:
    return dict(load_upload_policy()["moderation"])
