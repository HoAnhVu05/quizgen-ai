# -*- coding: utf-8 -*-
"""Shared helper functions for plans, vouchers, quotas, and bank transfer detection."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

_DEFAULT_PLAN_TOKEN_LIMITS: Dict[str, int] = {
    "FREE": 200_000,
    "PRO_MONTH": 2_000_000,
    "PRO_YEAR": 3_000_000,
    "ENTERPRISE": 15_000_000,
}


def _main():
    return sys.modules[f"{__package__}.main"]


def _default_upload_limits_for_plan(code: str, price_vnd: int = 0) -> tuple[int, int, int]:
    c = (code or "FREE").strip().upper()
    if c == "FREE":
        return (15, 2, 8)
    if c == "ENTERPRISE" or int(price_vnd or 0) >= 500000:
        return (80, 5, 30)
    return (50, 3, 15)


def _enrich_plan_upload_fields(p: Dict[str, Any]) -> Dict[str, Any]:
    def_mb, def_burst, def_hourly = _default_upload_limits_for_plan(
        str(p.get("code") or "FREE"),
        int(p.get("price_vnd") or 0),
    )
    mb = p.get("max_upload_mb")
    b2 = p.get("upload_burst_2m")
    hr = p.get("upload_hourly")
    p["max_upload_mb"] = max(1, min(100, int(mb))) if mb is not None and int(mb) > 0 else def_mb
    p["upload_burst_2m"] = max(1, min(50, int(b2))) if b2 is not None and int(b2) > 0 else def_burst
    p["upload_hourly"] = max(1, min(500, int(hr))) if hr is not None and int(hr) > 0 else def_hourly
    return p


def _count_actual_user_documents(candidate_uids: List[str]) -> Optional[int]:
    m = _main()
    uids = [u for u in candidate_uids if u]
    if not uids:
        return None
    doc_conn = m.open_db_connection(
        m.DOCUMENT_DB_PATH,
        search_path="documents,public",
        database_url=m.DATABASE_URL,
        readonly=True,
        timeout=2.5,
    )
    if not doc_conn:
        return None
    try:
        cur = doc_conn.cursor()
        ph = ",".join("?" for _ in uids)
        cur.execute(
            f"""
            SELECT COUNT(*) FROM documents
            WHERE user_id IN ({ph})
              AND COALESCE(status, '') NOT IN ('error', 'cancelled', 'awaiting_ocr_confirm', 'quarantined', 'rejected_final')
            """,
            tuple(uids),
        )
        row = cur.fetchone()
        return int(row[0]) if row and row[0] is not None else 0
    except Exception:
        return None
    finally:
        doc_conn.close()


def _resolve_plan_token_limit(raw_limit: Any, plan_code: Optional[str]) -> int:
    code_up = (plan_code or "FREE").strip().upper()
    if code_up in ("PRO", "STANDARD"):
        code_up = "PRO_MONTH"
    if raw_limit is not None:
        try:
            val = int(raw_limit)
            if val >= 0:
                return val
        except (TypeError, ValueError):
            pass
    return _DEFAULT_PLAN_TOKEN_LIMITS.get(code_up, 200_000)


def _validate_and_compute_voucher(conn, raw_code: str, base_amount: int) -> Dict[str, Any]:
    m = _main()
    clean_code = (raw_code or "").strip().upper()
    if not clean_code:
        raise HTTPException(status_code=400, detail="Vui lòng nhập mã giảm giá.")
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM vouchers WHERE UPPER(code) = ?", (clean_code,))
    v_row = cursor.fetchone()
    if not v_row:
        raise HTTPException(status_code=404, detail=f"Mã giảm giá '{clean_code}' không tồn tại hoặc chưa được Admin phát hành.")
    v = dict(v_row)
    if int(v.get("is_active") if v.get("is_active") is not None else 1) != 1:
        raise HTTPException(status_code=400, detail=f"Mã giảm giá '{clean_code}' đã ngừng áp dụng.")
    exp_raw = str(v.get("expires_at") or "").strip()
    if exp_raw:
        exp_dt = m._parse_dt_naive(exp_raw)
        if exp_dt is not None:
            if len(exp_raw) == 10:
                exp_dt = exp_dt.replace(hour=23, minute=59, second=59)
            now_utc_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            if now_utc_naive > exp_dt:
                raise HTTPException(status_code=400, detail=f"Mã giảm giá '{clean_code}' đã hết hạn sử dụng.")
    max_uses = int(v.get("max_uses") or 0)
    used_count = int(v.get("used_count") or 0)
    if max_uses > 0 and used_count >= max_uses:
        raise HTTPException(status_code=400, detail=f"Mã giảm giá '{clean_code}' đã hết lượt sử dụng ({used_count}/{max_uses}).")

    pct = max(0, min(100, int(v.get("discount_percent") or 0)))
    discount_amt = (int(base_amount) * pct) // 100
    final_amt = max(0, int(base_amount) - discount_amt)
    return {
        "code": v.get("code") or clean_code,
        "discount_percent": pct,
        "description": v.get("description") or "",
        "remaining_uses": max(0, max_uses - used_count) if max_uses > 0 else 999999,
        "original_amount_vnd": int(base_amount),
        "discount_amount_vnd": discount_amt,
        "final_amount_vnd": final_amt,
    }


def check_auto_detect_bank_transfer(order: dict) -> bool:
    """Tự động nhận diện giao dịch tiền về tài khoản MB Bank qua PayOS API hoặc SePay."""
    m = _main()
    if m.payos_client:
        try:
            payos_code = order.get("payos_order_code")
            if not payos_code:
                conn = m.get_db_connection()
                c = conn.cursor()
                c.execute("SELECT payos_order_code FROM orders WHERE id = ? OR order_code = ?", (order.get("id"), order.get("order_code")))
                r = c.fetchone()
                conn.close()
                if r and r["payos_order_code"]:
                    payos_code = r["payos_order_code"]
            if payos_code:
                info = m.payos_client.payment_requests.get(int(payos_code))
                if info and getattr(info, "status", "") == "PAID":
                    amt = getattr(info, "amount_paid", 0) or order["amount_vnd"]
                    print(f"[PAYOS AUTO-DETECT] Nhận diện thành công tiền về MB Bank #{order['order_code']} ({amt:,}đ). Tự động kích hoạt!")
                    m._activate_subscription(order, bank_ref=f"PAYOS_{payos_code}")
                    return True
        except Exception as e:
            m.logger.warning("[PAYOS AUTO-DETECT] %s", e)

    token = os.getenv("SEPAY_API_TOKEN", "")
    if token:
        try:
            import httpx
            headers = {"Authorization": f"Bearer {token}"}
            resp = httpx.get("https://my.sepay.vn/userapi/transactions/list", headers=headers, params={"limit": 20}, timeout=4.0)
            if resp.status_code == 200:
                tx_list = resp.json().get("transactions", [])
                for tx in tx_list:
                    content = (str(tx.get("transaction_content", "")) + " " + str(tx.get("description", ""))).upper()
                    amt = int(tx.get("amount_in") or 0)
                    if order["order_code"] in content and amt >= order["amount_vnd"]:
                        print(f"[AUTO-DETECT] Nhận diện thành công tiền về #{order['order_code']} ({amt:,}đ). Tự động kích hoạt!")
                        m._activate_subscription(order, bank_ref=str(tx.get("id") or "SEPAY_AUTO"))
                        return True
        except Exception as e:
            print(f"[AUTO-DETECT WARNING] Lỗi SePay API: {e}")
    return False
