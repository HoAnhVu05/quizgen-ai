# -*- coding: utf-8 -*-
"""Idempotent subscription activation and payment webhook processing."""

from __future__ import annotations

import hmac
import json
import os
import re
import sys
import uuid
from datetime import timedelta
from typing import Any, Dict

from fastapi import HTTPException


def _main():
    return sys.modules[f"{__package__}.main"]


def _activate_subscription(order: dict, bank_ref: str = "QR_AUTO_PAY", voucher_claimed: bool = False):
    """Hàm nội bộ kích hoạt gói cước idempotent (UTC chuẩn, cộng dồn ngày còn lại) và gửi email hóa đơn."""
    m = _main()
    conn = m.get_db_connection()
    cursor = conn.cursor()

    now_utc = m._utc_now_naive()
    now_str = now_utc.strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
    UPDATE orders
    SET status = 'COMPLETED', paid_at = ?, bank_reference = ?
    WHERE id = ? AND status != 'COMPLETED'
    """, (now_str, bank_ref, order["id"]))
    was_newly_completed = (cursor.rowcount or 0) > 0
    if not was_newly_completed:
        conn.commit()
        conn.close()
        return

    v_code = str(order.get("voucher_code") or "").strip().upper()
    if v_code and not voucher_claimed:
        cursor.execute("""
        UPDATE vouchers
        SET used_count = COALESCE(used_count, 0) + 1
        WHERE UPPER(code) = ?
          AND is_active = TRUE
          AND (COALESCE(max_uses, 0) <= 0 OR COALESCE(used_count, 0) < max_uses)
        """, (v_code,))

    cursor.execute("SELECT * FROM plans WHERE id = ?", (order["plan_id"],))
    plan = cursor.fetchone()
    duration = int(plan["duration_days"]) if plan else 30

    canonical_order_uid, order_uids, _ = m.resolve_canonical_account_ids(
        order["user_id"],
        email=order.get("user_email"),
        auth_db_path=m.AUTH_DB_PATH,
        database_url=m.DATABASE_URL,
    )
    target_order_uid = canonical_order_uid or order["user_id"]
    all_order_uids = [u for u in order_uids if u] or [target_order_uid]
    ph_uids = ",".join("?" for _ in all_order_uids)

    cursor.execute(
        f"SELECT expires_at FROM subscriptions WHERE user_id IN ({ph_uids}) AND status = 'active' AND UPPER(plan_code) != 'FREE'",
        tuple(all_order_uids),
    )
    base_time = now_utc
    for exp_row in cursor.fetchall():
        exp_val = m._parse_dt_naive(exp_row[0] if isinstance(exp_row, (tuple, list)) else exp_row["expires_at"])
        if exp_val and exp_val > base_time:
            base_time = exp_val
    new_expires_dt = base_time + timedelta(days=duration)
    expires_at = new_expires_dt.strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute(
        f"UPDATE subscriptions SET status = 'cancelled' WHERE user_id IN ({ph_uids}) AND status = 'active'",
        tuple(all_order_uids),
    )

    sub_id = f"sub_{uuid.uuid4().hex[:12]}"
    cursor.execute("""
    INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at)
    VALUES (?, ?, ?, ?, 'active', ?, ?)
    """, (sub_id, target_order_uid, order["plan_id"], order["plan_code"], now_str, expires_at))

    cursor.execute("""
    INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date)
    VALUES (?, ?, 0, 0, 0, ?)
    ON CONFLICT(user_id) DO UPDATE SET
        plan_code = excluded.plan_code,
        updated_at = CURRENT_TIMESTAMP
    """, (target_order_uid, order["plan_code"], (now_utc + timedelta(days=30)).strftime("%Y-%m-%d")))

    conn.commit()
    conn.close()

    try:
        auth_conn = m.open_db_connection(m.AUTH_DB_PATH, search_path="auth,public", database_url=m.DATABASE_URL, timeout=5.0)
        if auth_conn:
            cursor_auth = auth_conn.cursor()
            cursor_auth.execute("PRAGMA table_info(users)")
            cols = [c[1] for c in cursor_auth.fetchall()]
            if "plan_tier" not in cols:
                cursor_auth.execute("ALTER TABLE users ADD COLUMN plan_tier TEXT DEFAULT 'FREE'")
            if "plan_expires_at" in cols:
                cursor_auth.execute(
                    "UPDATE users SET plan_tier = ?, plan_expires_at = ? WHERE id = ? OR LOWER(email) = LOWER(?)",
                    (order["plan_code"], expires_at, target_order_uid, order["user_email"]),
                )
            else:
                cursor_auth.execute(
                    "UPDATE users SET plan_tier = ? WHERE id = ? OR LOWER(email) = LOWER(?)",
                    (order["plan_code"], target_order_uid, order["user_email"]),
                )
            auth_conn.commit()
            auth_conn.close()
            print(f"[PAYMENT-SERVICE] Đã cập nhật plan_tier = {order['plan_code']} cho user {order['user_email']}")
    except Exception as e:
        print(f"[PAYMENT-SERVICE - WARNING] Không thể đồng bộ sang auth DB: {str(e)}")

    m.send_payment_success_email(
        to_email=order["user_email"],
        user_name=order["user_name"],
        order_code=order["order_code"],
        plan_name=order["plan_name"],
        amount_vnd=order["amount_vnd"],
        expires_at_str=now_utc.strftime("%d/%m/%Y") + " đến " + new_expires_dt.strftime("%d/%m/%Y"),
        payment_method="VietQR (Chuyển khoản 24/7)",
    )
    print(f"[PAYMENT-SERVICE] Kích hoạt thành công đơn hàng #{order['order_code']} cho {order['user_email']}.")


def _process_payment_webhook_sync(data: Dict[str, Any], headers_lower: Dict[str, str]) -> Dict[str, Any]:
    """Xử lý đồng bộ webhook thanh toán (SQLite/PostgreSQL, PayOS/SePay, kích hoạt gói & gửi email)."""
    m = _main()
    idem_key = headers_lower.get("x-idempotency-key") or str(data.get("referenceCode") or data.get("id") or "")
    if not idem_key and "data" in data and isinstance(data["data"], dict):
        idem_key = str(data["data"].get("reference") or data["data"].get("orderCode") or "")

    conn = m.get_db_connection()
    try:
        cursor = conn.cursor()
        if idem_key:
            cursor.execute("SELECT response_payload FROM webhook_idempotency_logs WHERE idempotency_key = ?", (idem_key,))
            cached_idem = cursor.fetchone()
            if cached_idem:
                try:
                    resp_json = json.loads(cached_idem[0])
                except Exception:
                    resp_json = {"status": "idempotent_duplicate"}
                return {
                    **resp_json,
                    "isIdempotentDuplicate": True,
                    "idempotencyKey": idem_key,
                    "message": "Giao dịch webhook đã được xử lý an toàn trước đó (Idempotency Protected).",
                }

        if m.payos_client and "data" in data and isinstance(data["data"], dict) and "orderCode" in data["data"]:
            try:
                if hasattr(m.payos_client, "webhooks") and hasattr(m.payos_client.webhooks, "verify"):
                    verified_data = m.payos_client.webhooks.verify(data)
                else:
                    verified_data = m.payos_client.verifyPaymentWebhookData(data)
                order_code_num = getattr(verified_data, "order_code", None)
                if order_code_num is None:
                    order_code_num = getattr(verified_data, "orderCode", None)
                if order_code_num is None and isinstance(verified_data, dict):
                    order_code_num = verified_data.get("order_code") or verified_data.get("orderCode")
                wh_amount = getattr(verified_data, "amount", None)
                if wh_amount is None and isinstance(verified_data, dict):
                    wh_amount = verified_data.get("amount")
                wh_code = str(
                    getattr(verified_data, "code", None)
                    or (verified_data.get("code") if isinstance(verified_data, dict) else "00")
                    or "00"
                )
                if wh_code != "00":
                    return {"status": "ignored", "message": f"Webhook PayOS mã {wh_code} không phải giao dịch thành công."}
                cursor.execute("SELECT * FROM orders WHERE payos_order_code = ?", (order_code_num,))
                order = cursor.fetchone()
                if order:
                    o = dict(order)
                    expected_amount = int(o.get("amount_vnd") or 0)
                    if wh_amount is not None and int(wh_amount) < expected_amount:
                        raise HTTPException(status_code=400, detail="Số tiền PayOS webhook không khớp đơn hàng.")
                    if o["status"] != "COMPLETED":
                        m._activate_subscription(o, bank_ref=f"PAYOS_WEBHOOK_{order_code_num}")
                        print(f"[PAYOS WEBHOOK] Kích hoạt thành công đơn hàng #{o['order_code']}!")
                    resp = {"status": "success", "message": f"Duyệt thành công PayOS đơn #{order_code_num}"}
                    if idem_key:
                        cursor.execute("""
                            INSERT INTO webhook_idempotency_logs (idempotency_key, order_code, source, status, response_payload)
                            VALUES (?, ?, ?, ?, ?)
                            ON CONFLICT(idempotency_key) DO NOTHING
                        """, (idem_key, o["order_code"], "payos", "COMPLETED", json.dumps(resp)))
                        conn.commit()
                    return resp
                return {
                    "status": "ignored",
                    "code": "00",
                    "message": f"PayOS webhook verified nhưng không tìm thấy đơn #{order_code_num} (webhook test/ping).",
                }
            except HTTPException:
                raise
            except Exception as err:
                print(f"[PAYOS WEBHOOK WARNING] Xác thực webhook PayOS lỗi: {err}")
                raise HTTPException(status_code=401, detail="Chữ ký PayOS Webhook không hợp lệ.")

        webhook_secret = os.getenv("PAYMENT_WEBHOOK_SECRET", "").strip()
        allow_unverified = os.getenv("ALLOW_UNVERIFIED_WEBHOOK", "false").lower() == "true"
        if not webhook_secret:
            if not allow_unverified:
                raise HTTPException(
                    status_code=503,
                    detail="PAYMENT_WEBHOOK_SECRET chưa được cấu hình. Từ chối kích hoạt webhook tự động.",
                )
        else:
            provided_secret = (
                headers_lower.get("x-webhook-secret")
                or headers_lower.get("authorization", "").replace("Apikey ", "").strip()
            )
            if not provided_secret or not hmac.compare_digest(provided_secret, webhook_secret):
                raise HTTPException(status_code=401, detail="Webhook secret không hợp lệ.")

        content = str(data.get("content") or data.get("description") or data.get("transfer_content") or "")
        amount = int(data.get("transferAmount") or data.get("amount") or 0)
        match = re.search(r"QUIZGEN\s*(QZ\d+)", content, re.IGNORECASE)
        if not match:
            return {"status": "ignored", "message": "Nội dung chuyển khoản không chứa mã QuizGen hợp lệ."}

        order_code = match.group(1).upper()
        cursor.execute("SELECT * FROM orders WHERE order_code = ?", (order_code,))
        order = cursor.fetchone()
        if not order:
            return {"status": "not_found", "message": f"Không tìm thấy đơn hàng {order_code}."}

        o = dict(order)
        if o["status"] == "COMPLETED":
            return {"status": "already_completed", "message": "Đơn hàng đã được duyệt trước đó."}

        expected_amount = int(o.get("amount_vnd") or 0)
        if amount <= 0 or amount < expected_amount:
            raise HTTPException(
                status_code=400,
                detail=f"Số tiền chuyển khoản ({amount}đ) không đủ để kích hoạt đơn hàng ({expected_amount}đ).",
            )

        m._activate_subscription(o, bank_ref=str(data.get("referenceCode") or data.get("id") or "WEBHOOK_MATCH"))
        resp = {"status": "success", "message": f"Đã duyệt tự động đơn hàng {order_code}."}
        if idem_key:
            try:
                cursor.execute("""
                    INSERT INTO webhook_idempotency_logs (idempotency_key, order_code, source, status, response_payload)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(idempotency_key) DO NOTHING
                """, (idem_key, order_code, "sepay_casso", "COMPLETED", json.dumps(resp)))
                conn.commit()
            except Exception as idem_err:
                print(f"[PAYMENT-WEBHOOK WARNING] Không thể ghi idempotency log: {idem_err}")
        return resp
    finally:
        conn.close()
