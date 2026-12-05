import json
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

DEFAULT_SYSTEM_CONFIG: Dict[str, Any] = {
    "allow_registration": True,
    "default_ai_model": "gemini-2.5-flash",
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
    "updated_at": None,
    "updated_by": "quizgen.ai.team@gmail.com",
}

ALLOWED_UPLOAD_LIMITS_MB = {15, 25, 50, 100}
ALLOWED_AI_MODELS = {
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-1.5-pro",
    "claude-3-5-sonnet",
    "local-ollama",
}


class SystemConfigUpdateRequest(BaseModel):
    allow_registration: Optional[bool] = None
    default_ai_model: Optional[str] = None
    max_upload_mb: Optional[int] = None
    peak_exam_mode: Optional[bool] = None
    vat_rate_percent: Optional[float] = None
    feature_flags: Optional[Dict[str, bool]] = None
    actor_email: Optional[str] = None


class ClearCacheRequest(BaseModel):
    actor_email: Optional[str] = None


def _merge_with_defaults(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    merged: Dict[str, Any] = {
        "allow_registration": bool(DEFAULT_SYSTEM_CONFIG["allow_registration"]),
        "default_ai_model": str(DEFAULT_SYSTEM_CONFIG["default_ai_model"]),
        "max_upload_mb": int(DEFAULT_SYSTEM_CONFIG["max_upload_mb"]),
        "peak_exam_mode": bool(DEFAULT_SYSTEM_CONFIG["peak_exam_mode"]),
        "vat_rate_percent": DEFAULT_SYSTEM_CONFIG["vat_rate_percent"],
        "feature_flags": dict(DEFAULT_SYSTEM_CONFIG["feature_flags"]),
        "updated_at": DEFAULT_SYSTEM_CONFIG["updated_at"],
        "updated_by": DEFAULT_SYSTEM_CONFIG["updated_by"],
    }
    if not isinstance(raw, dict):
        return merged

    if isinstance(raw.get("allow_registration"), bool):
        merged["allow_registration"] = raw["allow_registration"]
    if isinstance(raw.get("default_ai_model"), str) and raw["default_ai_model"].strip():
        merged["default_ai_model"] = raw["default_ai_model"].strip()
    if raw.get("max_upload_mb") is not None:
        try:
            mb = int(raw["max_upload_mb"])
            if mb in ALLOWED_UPLOAD_LIMITS_MB:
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
    """Đọc cấu hình vận hành hệ thống thực tế từ admin.db (đồng bộ đa dịch vụ & frontend)."""
    cfg = load_system_config(db)
    return {
        "status": "success",
        "config": cfg,
    }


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
            raise HTTPException(status_code=400, detail="Hạn mức tải giáo trình phải là 15, 25, 50 hoặc 100 MB.")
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
    return {
        "status": "success",
        "config": current,
        "changed": changed_parts,
    }


@router.post("/system-config/clear-cache", dependencies=[Depends(get_current_admin)])
@router.post("/admin/system-config/clear-cache", dependencies=[Depends(get_current_admin)])
def clear_system_cache(req: Optional[ClearCacheRequest] = None, db: Session = Depends(get_db)):
    """Dọn sạch bộ nhớ đệm phân tích trên admin-service và ghi log kiểm toán."""
    cleared = clear_analytics_cache()
    actor = (req.actor_email if req and req.actor_email else "quizgen.ai.team@gmail.com").strip()
    db.add(AdminAuditLogDB(
        actor_email=actor,
        action="SYSTEM_CACHE_CLEARED",
        detail=f"Dọn sạch {cleared} mục bộ nhớ đệm phân tích hệ thống.",
        severity="info",
    ))
    db.commit()
    return {
        "status": "success",
        "cleared_entries": cleared,
        "message": f"Đã dọn sạch {cleared} mục bộ nhớ đệm trên máy chủ và đồng bộ lại CSDL.",
    }
