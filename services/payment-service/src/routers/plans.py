# -*- coding: utf-8 -*-
"""Plan catalog and voucher validation endpoints."""

from __future__ import annotations

import json
import re
import sys
import uuid
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException

from ..auth import require_admin_actor
from ..payment_helpers import _default_upload_limits_for_plan, _enrich_plan_upload_fields, _validate_and_compute_voucher
from ..schemas import PlanCreateRequest, PlanUpdateRequest, VoucherValidateRequest

router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.get(
    "/plans",
    tags=["quanta_tool"],
    description="Lấy danh sách các gói nâng cấp tài khoản và hạn mức tài nguyên đang mở bán.",
)
def get_plans(include_all: bool = False):
    conn = _main().get_db_connection()
    cursor = conn.cursor()
    if include_all:
        cursor.execute("SELECT * FROM plans ORDER BY price_vnd ASC")
    else:
        cursor.execute("SELECT * FROM plans WHERE is_active = TRUE ORDER BY price_vnd ASC")
    rows = cursor.fetchall()
    conn.close()
    plans = []
    for r in rows:
        p = dict(r)
        p["features"] = json.loads(p["features_json"]) if p.get("features_json") else []
        _enrich_plan_upload_fields(p)
        plans.append(p)
    return {"plans": plans}


@router.post("/plans")
def create_plan(payload: PlanCreateRequest, _admin: Dict[str, str] = Depends(require_admin_actor)):
    clean_code = re.sub(r"[^A-Z0-9_]", "_", (payload.code or "").strip().upper()).strip("_")
    clean_name = (payload.name or "").strip()
    if not clean_code or len(clean_code) < 2:
        raise HTTPException(status_code=400, detail="Mã gói không hợp lệ (tối thiểu 2 ký tự chữ/số).")
    if not clean_name:
        raise HTTPException(status_code=400, detail="Tên hiển thị gói cước không được để trống.")
    if payload.price_vnd < 0 or payload.duration_days < 0:
        raise HTTPException(status_code=400, detail="Đơn giá và chu kỳ ngày phải lớn hơn hoặc bằng 0.")

    conn = _main().get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM plans WHERE UPPER(code) = ?", (clean_code,))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=400, detail=f"Mã gói '{clean_code}' đã tồn tại trong hệ thống.")

    plan_id = f"plan_{clean_code.lower()}_{uuid.uuid4().hex[:6]}"
    features_list = [f.strip() for f in (payload.features or []) if f and f.strip()]
    tok_limit = max(0, int(payload.token_limit if payload.token_limit is not None else 200000))
    def_mb, def_burst, def_hourly = _default_upload_limits_for_plan(clean_code, int(payload.price_vnd or 0))
    eff_mb = max(1, min(100, int(payload.max_upload_mb))) if payload.max_upload_mb is not None else def_mb
    eff_burst = max(1, min(50, int(payload.upload_burst_2m))) if payload.upload_burst_2m is not None else def_burst
    eff_hourly = max(1, min(500, int(payload.upload_hourly))) if payload.upload_hourly is not None else def_hourly
    cursor.execute(
        """
        INSERT INTO plans (
            id, name, code, price_vnd, duration_days,
            max_documents, max_questions_month, max_exams_month, token_limit,
            max_upload_mb, upload_burst_2m, upload_hourly,
            allow_qti_export, allow_full_bloom, features_json,
            is_popular, is_active
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            plan_id, clean_name, clean_code, int(payload.price_vnd), int(payload.duration_days),
            int(payload.max_documents), int(payload.max_questions_month), int(payload.max_exams_month),
            tok_limit, eff_mb, eff_burst, eff_hourly,
            bool(payload.allow_qti_export), bool(payload.allow_full_bloom),
            json.dumps(features_list, ensure_ascii=False), bool(payload.is_popular), bool(payload.is_active),
        ),
    )
    conn.commit()
    cursor.execute("SELECT * FROM plans WHERE id = ?", (plan_id,))
    created = dict(cursor.fetchone())
    conn.close()
    created["features"] = json.loads(created["features_json"]) if created.get("features_json") else []
    _enrich_plan_upload_fields(created)
    return {"status": "created", "message": f"Đã tạo gói cước {clean_name} ({clean_code}) thành công!", "plan": created}


@router.delete("/plans/{plan_id}")
def delete_plan(plan_id: str, force: bool = False, _admin: Dict[str, str] = Depends(require_admin_actor)):
    conn = _main().get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM plans WHERE id = ? OR code = ?", (plan_id, plan_id))
    plan = cursor.fetchone()
    if not plan:
        conn.close()
        raise HTTPException(status_code=404, detail="Không tìm thấy gói cước cần xóa.")
    actual_id = plan["id"]
    plan_code = (plan["code"] or "").upper()
    if plan_code == "FREE":
        conn.close()
        raise HTTPException(status_code=400, detail="Không thể xóa gói FREE mặc định của hệ thống.")
    cursor.execute(
        "SELECT COUNT(*) AS cnt FROM subscriptions WHERE (plan_id = ? OR UPPER(plan_code) = ?) AND status = 'active'",
        (actual_id, plan_code),
    )
    active_subs = int(cursor.fetchone()["cnt"] or 0)
    if active_subs > 0 and not force:
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"Gói '{plan['name']}' đang có {active_subs} thuê bao hoạt động. Hãy tắt mở bán hoặc chuyển người dùng sang gói khác trước khi xóa.",
        )
    cursor.execute("DELETE FROM plans WHERE id = ?", (actual_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted", "plan_id": actual_id, "code": plan_code, "message": f"Đã xóa gói cước {plan['name']} ({plan_code}) thành công!"}


@router.put("/plans/{plan_id}")
@router.post("/plans/{plan_id}")
def update_plan(plan_id: str, payload: PlanUpdateRequest, _admin: Dict[str, str] = Depends(require_admin_actor)):
    m = _main()
    conn = m.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM plans WHERE id = ? OR code = ?", (plan_id, plan_id))
    plan = cursor.fetchone()
    if not plan:
        conn.close()
        raise HTTPException(status_code=404, detail="Không tìm thấy gói cước.")
    actual_id = plan["id"]
    updates, values = [], []
    simple_fields = (
        ("name", payload.name),
        ("price_vnd", payload.price_vnd),
        ("duration_days", payload.duration_days),
        ("max_documents", payload.max_documents),
        ("max_questions_month", payload.max_questions_month),
        ("max_exams_month", payload.max_exams_month),
    )
    for col, val in simple_fields:
        if val is not None:
            updates.append(f"{col} = ?")
            values.append(val)
    if payload.token_limit is not None:
        updates.append("token_limit = ?")
        values.append(max(0, int(payload.token_limit)))
    clamped_mb: Optional[int] = None
    if payload.max_upload_mb is not None:
        clamped_mb = max(1, min(100, int(payload.max_upload_mb)))
        updates.append("max_upload_mb = ?")
        values.append(clamped_mb)
    if payload.upload_burst_2m is not None:
        updates.append("upload_burst_2m = ?")
        values.append(max(1, min(50, int(payload.upload_burst_2m))))
    if payload.upload_hourly is not None:
        updates.append("upload_hourly = ?")
        values.append(max(1, min(500, int(payload.upload_hourly))))
    if payload.allow_qti_export is not None:
        updates.append("allow_qti_export = ?")
        values.append(bool(payload.allow_qti_export))
    if payload.allow_full_bloom is not None:
        updates.append("allow_full_bloom = ?")
        values.append(bool(payload.allow_full_bloom))
    if payload.features is not None:
        updates.append("features_json = ?")
        values.append(json.dumps(payload.features, ensure_ascii=False))
    elif clamped_mb is not None and plan["features_json"]:
        try:
            existing_feats = json.loads(plan["features_json"])
            if isinstance(existing_feats, list):
                updated_feats = [
                    re.sub(r"≤\s*\d+\s*MB", f"≤ {clamped_mb}MB", str(item), flags=re.IGNORECASE)
                    if isinstance(item, str) else item
                    for item in existing_feats
                ]
                if updated_feats != existing_feats:
                    updates.append("features_json = ?")
                    values.append(json.dumps(updated_feats, ensure_ascii=False))
        except Exception as exc:
            m.logger.warning("[PAYMENT-SERVICE] Invalid plan features_json: %s", exc)
    if payload.is_popular is not None:
        updates.append("is_popular = ?")
        values.append(bool(payload.is_popular))
    if payload.is_active is not None:
        updates.append("is_active = ?")
        values.append(bool(payload.is_active))
    if updates:
        values.append(actual_id)
        cursor.execute(f"UPDATE plans SET {', '.join(updates)} WHERE id = ?", values)
        conn.commit()
    cursor.execute("SELECT * FROM plans WHERE id = ?", (actual_id,))
    updated_row = cursor.fetchone()
    conn.close()
    res = dict(updated_row)
    res["features"] = json.loads(res["features_json"]) if res.get("features_json") else []
    _enrich_plan_upload_fields(res)
    print(f"[PAYMENT-SERVICE] Đã cập nhật gói cước {actual_id}: {res['name']} - {res['price_vnd']:,}đ")
    return {"message": "Cập nhật gói cước thành công", "plan": res}


@router.post(
    "/vouchers/validate",
    tags=["quanta_tool"],
    description="Kiểm tra tính hợp lệ của mã giảm giá và tính số tiền sau khi áp dụng.",
)
def validate_voucher_endpoint(payload: VoucherValidateRequest):
    conn = _main().get_db_connection()
    try:
        base_amount = 0
        if payload.plan_id:
            cursor = conn.cursor()
            cursor.execute("SELECT price_vnd FROM plans WHERE id = ? AND is_active = TRUE", (payload.plan_id,))
            p_row = cursor.fetchone()
            if p_row:
                base_amount = int(p_row["price_vnd"] or 0)
        info = _validate_and_compute_voucher(conn, payload.code, base_amount)
        return {"status": "success", "valid": True, **info}
    finally:
        conn.close()
