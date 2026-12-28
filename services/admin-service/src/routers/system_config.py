import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB
from ..auth import get_current_admin
from ..shared import clear_analytics_cache

router = APIRouter()
SYSTEM_CONFIG_KEY = "system_master_config"
_SYS_CFG_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_SYS_CFG_TTL = 15.0

DEFAULT_UPLOAD_POLICY: Dict[str, Any] = {
    "tiers": {
        "free": {
            "max_mb": 15,
            "max_docs": 3,
            "burst_2m": 2,
            "hourly": 8,
        },
        "pro": {
            "max_mb": 50,
            "max_docs": 999999,
            "burst_2m": 3,
            "hourly": 15,
        },
        "enterprise": {
            "max_mb": 80,
            "max_docs": 999999,
            "burst_2m": 5,
            "hourly": 30,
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
        "max_ocr_pages_per_doc": int(os.getenv("MAX_OCR_REQUIRED_PAGES", "300")),
        "confirm_ocr_threshold_pages": int(os.getenv("CONFIRM_OCR_THRESHOLD_PAGES", "10")),
        "ocr_max_seconds_per_doc": int(os.getenv("OCR_MAX_SECONDS_PER_DOC", "1800")),
        "pending_ocr_confirm_limit": 3,
        "nsfw_guard_enabled": True,
        "nsfw_onnx_threshold_pct": 35,
        "ai_moderation_enabled": True,
        "worker_dispatch_enabled": True,
        "worker_lease_ttl_seconds": 300,
        "worker_max_attempts": 3,
        "worker_auto_retry_on_fail": True,
    },
}

DEFAULT_SYSTEM_CONFIG: Dict[str, Any] = {
    "allow_registration": True,
    "default_ai_model": "gemini-3-flash-preview",
    "max_upload_mb": 50,
    "peak_exam_mode": False,
    "vat_rate_percent": 8,
    "feature_flags": {
        "forum_enabled": True,
        "qgroup_enabled": True,
        "payments_enabled": True,
        "ai_copilot_enabled": True,
        "qti_export_enabled": True,
    },
    "upload_policy": {
        "tiers": {k: dict(v) for k, v in DEFAULT_UPLOAD_POLICY["tiers"].items()},
        "moderation": dict(DEFAULT_UPLOAD_POLICY["moderation"]),
    },
    "updated_at": None,
    "updated_by": "quizgen.ai.team@gmail.com",
}

ALLOWED_UPLOAD_LIMITS_MB = {15, 25, 50, 80, 100}
ALLOWED_AI_MODELS = {
    "gemini-3-flash-preview",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-3.1-flash-lite-preview",
}


class SystemConfigUpdateRequest(BaseModel):
    allow_registration: Optional[bool] = None
    default_ai_model: Optional[str] = None
    max_upload_mb: Optional[int] = None
    peak_exam_mode: Optional[bool] = None
    vat_rate_percent: Optional[float] = None
    feature_flags: Optional[Dict[str, bool]] = None
    upload_policy: Optional[Dict[str, Any]] = None
    actor_email: Optional[str] = None


class ClearCacheRequest(BaseModel):
    actor_email: Optional[str] = None


def _clamp_int(val: Any, default_val: int, min_val: int, max_val: int) -> int:
    try:
        num = int(val)
    except (TypeError, ValueError):
        return default_val
    return max(min_val, min(max_val, num))


def _coerce_bool(val: Any, default_val: bool) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
    return default_val


_VALID_TIER_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{2,40}$")


def _default_tier_values(tier_key: str) -> Dict[str, int]:
    low = tier_key.strip().lower()
    if low in DEFAULT_UPLOAD_POLICY["tiers"]:
        return dict(DEFAULT_UPLOAD_POLICY["tiers"][low])
    if "enterprise" in low:
        return dict(DEFAULT_UPLOAD_POLICY["tiers"]["enterprise"])
    return dict(DEFAULT_UPLOAD_POLICY["tiers"]["pro"])


def _merge_upload_policy(raw_policy: Any) -> Dict[str, Any]:
    merged = {
        "tiers": {k: dict(v) for k, v in DEFAULT_UPLOAD_POLICY["tiers"].items()},
        "moderation": dict(DEFAULT_UPLOAD_POLICY["moderation"]),
    }
    if not isinstance(raw_policy, dict):
        return merged

    raw_tiers = raw_policy.get("tiers")
    if isinstance(raw_tiers, dict):
        candidate_keys = list(DEFAULT_UPLOAD_POLICY["tiers"].keys())
        for raw_k in raw_tiers.keys():
            if isinstance(raw_k, str) and raw_k not in candidate_keys and _VALID_TIER_KEY_RE.match(raw_k.strip()):
                candidate_keys.append(raw_k.strip())
        for tier_key in candidate_keys:
            defaults = _default_tier_values(tier_key)
            t_in = raw_tiers.get(tier_key)
            if not isinstance(t_in, dict):
                continue
            merged["tiers"][tier_key] = {
                "max_mb": _clamp_int(t_in.get("max_mb"), defaults["max_mb"], 1, 100),
                "max_docs": _clamp_int(t_in.get("max_docs"), defaults["max_docs"], 1, 999999),
                "burst_2m": _clamp_int(t_in.get("burst_2m"), defaults["burst_2m"], 1, 50),
                "hourly": _clamp_int(t_in.get("hourly"), defaults["hourly"], 1, 500),
            }

    raw_mod = raw_policy.get("moderation")
    mod_def = DEFAULT_UPLOAD_POLICY["moderation"]
    if isinstance(raw_mod, dict):
        merged["moderation"] = {
            "max_pdf_pages": _clamp_int(raw_mod.get("max_pdf_pages"), mod_def["max_pdf_pages"], 50, 10000),
            "max_quarantined_files": _clamp_int(raw_mod.get("max_quarantined_files"), mod_def["max_quarantined_files"], 1, 100),
            "simhash_threshold_pct": _clamp_int(raw_mod.get("simhash_threshold_pct"), mod_def["simhash_threshold_pct"], 50, 99),
            "shingle_threshold_pct": _clamp_int(raw_mod.get("shingle_threshold_pct"), mod_def["shingle_threshold_pct"], 50, 99),
            "strike_points_low": _clamp_int(raw_mod.get("strike_points_low"), mod_def["strike_points_low"], 1, 20),
            "strike_points_high": _clamp_int(raw_mod.get("strike_points_high"), mod_def["strike_points_high"], 1, 20),
            "strike_points_critical": _clamp_int(raw_mod.get("strike_points_critical"), mod_def["strike_points_critical"], 1, 20),
            "cooldown_strike_points": _clamp_int(raw_mod.get("cooldown_strike_points"), mod_def["cooldown_strike_points"], 1, 20),
            "cooldown_minutes": _clamp_int(raw_mod.get("cooldown_minutes"), mod_def["cooldown_minutes"], 1, 1440),
            "lock_strike_points": _clamp_int(raw_mod.get("lock_strike_points"), mod_def["lock_strike_points"], 2, 30),
            "lock_hours": _clamp_int(raw_mod.get("lock_hours"), mod_def["lock_hours"], 1, 720),
            "max_ocr_pages_per_doc": _clamp_int(raw_mod.get("max_ocr_pages_per_doc"), mod_def["max_ocr_pages_per_doc"], 10, 2000),
            "confirm_ocr_threshold_pages": _clamp_int(raw_mod.get("confirm_ocr_threshold_pages"), mod_def["confirm_ocr_threshold_pages"], 1, 200),
            "ocr_max_seconds_per_doc": _clamp_int(raw_mod.get("ocr_max_seconds_per_doc"), mod_def["ocr_max_seconds_per_doc"], 120, 7200),
            "pending_ocr_confirm_limit": _clamp_int(raw_mod.get("pending_ocr_confirm_limit"), mod_def["pending_ocr_confirm_limit"], 1, 20),
            "nsfw_guard_enabled": _coerce_bool(raw_mod.get("nsfw_guard_enabled"), bool(mod_def["nsfw_guard_enabled"])),
            "nsfw_onnx_threshold_pct": _clamp_int(raw_mod.get("nsfw_onnx_threshold_pct"), mod_def["nsfw_onnx_threshold_pct"], 15, 90),
            "ai_moderation_enabled": _coerce_bool(raw_mod.get("ai_moderation_enabled"), bool(mod_def["ai_moderation_enabled"])),
            "worker_dispatch_enabled": _coerce_bool(raw_mod.get("worker_dispatch_enabled"), bool(mod_def["worker_dispatch_enabled"])),
            "worker_lease_ttl_seconds": _clamp_int(raw_mod.get("worker_lease_ttl_seconds"), mod_def["worker_lease_ttl_seconds"], 60, 1800),
            "worker_max_attempts": _clamp_int(raw_mod.get("worker_max_attempts"), mod_def["worker_max_attempts"], 1, 10),
            "worker_auto_retry_on_fail": _coerce_bool(raw_mod.get("worker_auto_retry_on_fail"), bool(mod_def["worker_auto_retry_on_fail"])),
        }
        if merged["moderation"]["lock_strike_points"] < merged["moderation"]["cooldown_strike_points"]:
            merged["moderation"]["lock_strike_points"] = merged["moderation"]["cooldown_strike_points"] + 1
    return merged


def _merge_with_defaults(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    merged: Dict[str, Any] = {
        "allow_registration": bool(DEFAULT_SYSTEM_CONFIG["allow_registration"]),
        "default_ai_model": str(DEFAULT_SYSTEM_CONFIG["default_ai_model"]),
        "max_upload_mb": int(DEFAULT_SYSTEM_CONFIG["max_upload_mb"]),
        "peak_exam_mode": bool(DEFAULT_SYSTEM_CONFIG["peak_exam_mode"]),
        "vat_rate_percent": DEFAULT_SYSTEM_CONFIG["vat_rate_percent"],
        "feature_flags": dict(DEFAULT_SYSTEM_CONFIG["feature_flags"]),
        "upload_policy": _merge_upload_policy(None),
        "updated_at": DEFAULT_SYSTEM_CONFIG["updated_at"],
        "updated_by": DEFAULT_SYSTEM_CONFIG["updated_by"],
    }
    if not isinstance(raw, dict):
        return merged

    if isinstance(raw.get("allow_registration"), bool):
        merged["allow_registration"] = raw["allow_registration"]
    if isinstance(raw.get("default_ai_model"), str) and raw["default_ai_model"].strip():
        candidate_model = raw["default_ai_model"].strip()
        merged["default_ai_model"] = (
            candidate_model if candidate_model in ALLOWED_AI_MODELS else "gemini-3-flash-preview"
        )
    if raw.get("max_upload_mb") is not None:
        try:
            mb = int(raw["max_upload_mb"])
            if 1 <= mb <= 100:
                merged["max_upload_mb"] = mb
        except (TypeError, ValueError):
            pass
    if isinstance(raw.get("peak_exam_mode"), bool):
        merged["peak_exam_mode"] = raw["peak_exam_mode"]
    if raw.get("vat_rate_percent") is not None:
        try:
            merged["vat_rate_percent"] = float(raw["vat_rate_percent"])
        except (TypeError, ValueError):
            pass
    if isinstance(raw.get("feature_flags"), dict):
        for k, v in raw["feature_flags"].items():
            if k in merged["feature_flags"] and isinstance(v, bool):
                merged["feature_flags"][k] = v
    if isinstance(raw.get("upload_policy"), dict):
        merged["upload_policy"] = _merge_upload_policy(raw["upload_policy"])
    if raw.get("updated_at"):
        merged["updated_at"] = str(raw["updated_at"])
    if raw.get("updated_by"):
        merged["updated_by"] = str(raw["updated_by"])
    return merged


def load_system_config(db: Session) -> Dict[str, Any]:
    row = db.execute(select(AdminConfigDB).filter_by(key=SYSTEM_CONFIG_KEY)).scalar_one_or_none()
    if not row or not row.value:
        return _merge_with_defaults(None)
    try:
        parsed = json.loads(row.value)
        return _merge_with_defaults(parsed)
    except Exception:
        return _merge_with_defaults(None)


@router.get("/system-config")
@router.get("/admin/system-config")
def get_system_config(db: Session = Depends(get_db)):
    """Đọc cấu hình vận hành hệ thống thực tế từ admin.db (TTL cache 15s)."""
    now = time.monotonic()
    if _SYS_CFG_CACHE["data"] is not None and (now - _SYS_CFG_CACHE["ts"]) < _SYS_CFG_TTL:
        return {"status": "success", "config": _SYS_CFG_CACHE["data"]}
    cfg = load_system_config(db)
    _SYS_CFG_CACHE["ts"], _SYS_CFG_CACHE["data"] = now, cfg
    return {"status": "success", "config": cfg}


@router.put("/system-config", dependencies=[Depends(get_current_admin)])
@router.put("/admin/system-config", dependencies=[Depends(get_current_admin)])
def update_system_config(req: SystemConfigUpdateRequest, db: Session = Depends(get_db)):
    """Cập nhật cấu hình vận hành hệ thống vào admin.db và ghi nhật ký kiểm toán."""
    current = load_system_config(db)
    changed_parts = []

    if req.allow_registration is not None and req.allow_registration != current["allow_registration"]:
        current["allow_registration"] = bool(req.allow_registration)
        changed_parts.append(f"Cổng đăng ký={'MỞ' if req.allow_registration else 'KHÓA'}")

    if req.default_ai_model is not None:
        model_val = req.default_ai_model.strip()
        if model_val not in ALLOWED_AI_MODELS:
            raise HTTPException(status_code=400, detail=f"Mô hình AI '{model_val}' không hợp lệ.")
        if model_val != current["default_ai_model"]:
            current["default_ai_model"] = model_val
            changed_parts.append(f"Mô hình AI={model_val}")

    if req.max_upload_mb is not None:
        if req.max_upload_mb not in ALLOWED_UPLOAD_LIMITS_MB:
            raise HTTPException(
                status_code=400,
                detail="Hạn mức tải lên tối đa (max_upload_mb) chỉ hỗ trợ 15, 25, 50, 80 hoặc 100 MB.",
            )
        if req.max_upload_mb != current["max_upload_mb"]:
            current["max_upload_mb"] = int(req.max_upload_mb)
            changed_parts.append(f"Hạn mức upload={req.max_upload_mb}MB")

    if req.peak_exam_mode is not None and req.peak_exam_mode != current["peak_exam_mode"]:
        current["peak_exam_mode"] = bool(req.peak_exam_mode)
        changed_parts.append(f"Giờ cao điểm={'BẬT' if req.peak_exam_mode else 'TẮT'}")

    if req.vat_rate_percent is not None and float(req.vat_rate_percent) != float(current.get("vat_rate_percent", 8)):
        current["vat_rate_percent"] = float(req.vat_rate_percent)
        changed_parts.append(f"VAT={req.vat_rate_percent}%")

    if isinstance(req.feature_flags, dict):
        next_flags = dict(current["feature_flags"])
        for k, v in req.feature_flags.items():
            if k in next_flags and isinstance(v, bool) and next_flags[k] != v:
                next_flags[k] = v
                changed_parts.append(f"{k}={'BẬT' if v else 'TẮT'}")
        current["feature_flags"] = next_flags

    if isinstance(req.upload_policy, dict):
        prev_policy = current.get("upload_policy") or _merge_upload_policy(None)
        req_tiers = req.upload_policy.get("tiers") if isinstance(req.upload_policy.get("tiers"), dict) else {}
        all_tier_keys = set(DEFAULT_UPLOAD_POLICY["tiers"].keys()) | set(prev_policy.get("tiers", {}).keys()) | {
            k.strip() for k in req_tiers.keys() if isinstance(k, str) and _VALID_TIER_KEY_RE.match(k.strip())
        }
        merged_tiers = {}
        for k in all_tier_keys:
            base_t = prev_policy.get("tiers", {}).get(k, _default_tier_values(k))
            inc_t = req_tiers.get(k) if isinstance(req_tiers.get(k), dict) else {}
            merged_tiers[k] = {**base_t, **inc_t}
        merged_input = {
            "tiers": merged_tiers,
            "moderation": {
                **prev_policy.get("moderation", {}),
                **(req.upload_policy.get("moderation") or {}),
            },
        }
        next_policy = _merge_upload_policy(merged_input)
        if next_policy != prev_policy:
            current["upload_policy"] = next_policy
            pro_mb = _clamp_int(next_policy["tiers"]["pro"]["max_mb"], current["max_upload_mb"], 1, 100)
            current["max_upload_mb"] = pro_mb
            changed_parts.append("Chính sách Upload & Kiểm duyệt")
    elif req.max_upload_mb is not None and req.max_upload_mb in ALLOWED_UPLOAD_LIMITS_MB:
        pol = current.get("upload_policy") or _merge_upload_policy(None)
        pol["tiers"]["pro"]["max_mb"] = int(req.max_upload_mb)
        current["upload_policy"] = pol

    actor = (req.actor_email or "quizgen.ai.team@gmail.com").strip()
    current["updated_at"] = datetime.now(timezone.utc).replace(tzinfo=None).isoformat() + "Z"
    current["updated_by"] = actor

    row = db.execute(select(AdminConfigDB).filter_by(key=SYSTEM_CONFIG_KEY)).scalar_one_or_none()
    serialized = json.dumps(current, ensure_ascii=False)
    if not row:
        row = AdminConfigDB(
            key=SYSTEM_CONFIG_KEY,
            value=serialized,
            description="Cấu hình vận hành toàn hệ thống QuizGen AI",
            updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        db.add(row)
    else:
        row.value = serialized
        row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

    if changed_parts:
        db.add(AdminAuditLogDB(
            actor_email=actor,
            action="SYSTEM_CONFIG_UPDATED",
            detail="Cập nhật cài đặt vận hành: " + ", ".join(changed_parts),
            severity="warning" if (req.allow_registration is False or req.peak_exam_mode is True) else "info",
        ))

    db.commit()
    clear_analytics_cache()
    _SYS_CFG_CACHE["data"] = None
    return {"status": "success", "config": current, "changed": changed_parts}


@router.post("/system-config/clear-cache", dependencies=[Depends(get_current_admin)])
@router.post("/admin/system-config/clear-cache", dependencies=[Depends(get_current_admin)])
def clear_system_cache(req: Optional[ClearCacheRequest] = None, db: Session = Depends(get_db)):
    """Dọn sạch bộ nhớ đệm phân tích trên admin-service và ghi log kiểm toán."""
    cleared = clear_analytics_cache()
    _SYS_CFG_CACHE["data"] = None
    actor = (req.actor_email if req and req.actor_email else "quizgen.ai.team@gmail.com").strip()
    db.add(AdminAuditLogDB(
        actor_email=actor,
        action="SYSTEM_CACHE_CLEARED",
        detail=f"Dọn sạch {cleared} mục bộ nhớ đệm phân tích hệ thống.",
        severity="info",
    ))
    db.commit()
    return {"status": "success", "cleared_entries": cleared, "message": f"Đã dọn sạch {cleared} mục bộ nhớ đệm trên máy chủ và đồng bộ lại CSDL."}
