# -*- coding: utf-8 -*-
"""Order creation, history, status polling, auto-detect, and confirmation endpoints."""

from __future__ import annotations

import os
import secrets
import sys
import uuid
from datetime import datetime, timedelta
from typing import Dict, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from ..auth import _is_admin_actor, assert_owner_or_admin, require_actor
from ..payment_helpers import _validate_and_compute_voucher, check_auto_detect_bank_transfer
from ..schemas import OrderCreateRequest

router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post(
    "/orders/create",
    tags=["quanta_tool"],
    description="Khởi tạo đơn hàng nâng cấp gói cước và sinh mã thanh toán VietQR.",
)
def create_order(payload: OrderCreateRequest, actor: Dict[str, str] = Depends(require_actor)):
    m = _main()
    if isinstance(actor, dict):
        assert_owner_or_admin(actor, owner_user_id=payload.user_id, owner_email=payload.user_email)
    conn = m.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM plans WHERE id = ? AND is_active = TRUE", (payload.plan_id,))
    plan = cursor.fetchone()
    if not plan:
        conn.close()
        raise HTTPException(status_code=404, detail="Gói cước không tồn tại hoặc đã ngừng cung cấp.")

    original_amount = int(plan["price_vnd"] or 0)
    amount = original_amount
    applied_voucher: Optional[str] = None
    discount_percent = 0

    if payload.voucher_code and payload.voucher_code.strip():
        try:
            v_info = _validate_and_compute_voucher(conn, payload.voucher_code, original_amount)
            cursor.execute(
                """
                SELECT id FROM orders
                WHERE status = 'COMPLETED'
                  AND UPPER(COALESCE(voucher_code, '')) = UPPER(?)
                  AND (user_id = ? OR LOWER(user_email) = LOWER(?))
                LIMIT 1
                """,
                (str(v_info["code"]), payload.user_id, payload.user_email or ""),
            )
            if cursor.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Bạn đã sử dụng mã giảm giá '{v_info['code']}' cho một đơn hàng trước đó rồi.",
                )
        except Exception:
            conn.close()
            raise
        amount = int(v_info["final_amount_vnd"])
        applied_voucher = str(v_info["code"])
        discount_percent = int(v_info["discount_percent"])

    now_utc = m._utc_now_naive()
    if amount > 0:
        five_min_ago = (now_utc - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        now_utc_str = now_utc.strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute(
            """
            SELECT * FROM orders
            WHERE user_id = ? AND plan_id = ? AND COALESCE(voucher_code, '') = ?
              AND payment_method = ? AND amount_vnd = ? AND status = 'PENDING'
              AND expires_at > ? AND created_at >= ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (payload.user_id, plan["id"], applied_voucher or "", payload.payment_method, amount, now_utc_str, five_min_ago),
        )
        existing_row = cursor.fetchone()
        if existing_row:
            ex_ord = dict(existing_row)
            conn.close()
            try:
                exp_dt = datetime.strptime(str(ex_ord.get("expires_at") or "")[:19], "%Y-%m-%d %H:%M:%S")
                rem_sec = max(30, int((exp_dt - now_utc).total_seconds()))
            except Exception:
                rem_sec = 900
            return {
                "order_id": ex_ord.get("id"),
                "order_code": ex_ord.get("order_code"),
                "plan_id": ex_ord.get("plan_id"),
                "plan_name": ex_ord.get("plan_name"),
                "plan_code": ex_ord.get("plan_code"),
                "amount_vnd": int(ex_ord.get("amount_vnd") or amount),
                "original_amount_vnd": int(ex_ord.get("original_amount_vnd") or original_amount),
                "discount_percent": int(ex_ord.get("discount_percent") or discount_percent),
                "voucher_code": ex_ord.get("voucher_code"),
                "status": "PENDING",
                "instant_activated": False,
                "reused_existing": True,
                "transfer_content": ex_ord.get("transfer_content"),
                "bank_info": {
                    "bank_name": ex_ord.get("bank_name") or m.BANK_NAME,
                    "account_no": ex_ord.get("bank_account") or m.BANK_ACCOUNT_NO,
                    "account_name": ex_ord.get("bank_account_name") or m.BANK_ACCOUNT_NAME,
                },
                "qr_url": ex_ord.get("qr_url") or "",
                "countdown_seconds": rem_sec,
                "expires_at": ex_ord.get("expires_at"),
            }

    order_id = f"ord_{uuid.uuid4().hex[:12]}"
    unique_seed = secrets.randbelow(900_000_000) + 100_000_000
    payos_order_code = unique_seed
    order_code = f"QZ{str(unique_seed)[-6:]}"
    transfer_content = f"QUIZGEN {order_code}"
    expires_at = (now_utc + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
    bank_name, bank_account, bank_account_name = m.BANK_NAME, m.BANK_ACCOUNT_NO, m.BANK_ACCOUNT_NAME

    if amount <= 0:
        voucher_already_claimed = False
        if applied_voucher:
            cursor.execute(
                """
                UPDATE vouchers SET used_count = COALESCE(used_count, 0) + 1
                WHERE UPPER(code) = UPPER(?) AND is_active = TRUE
                  AND (COALESCE(max_uses, 0) <= 0 OR COALESCE(used_count, 0) < max_uses)
                """,
                (applied_voucher,),
            )
            if (cursor.rowcount or 0) != 1:
                conn.rollback()
                conn.close()
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mã giảm giá đã hết lượt sử dụng.")
            voucher_already_claimed = True
        cursor.execute("""
        INSERT INTO orders (
            id, order_code, user_id, user_email, user_name, plan_id, plan_code, plan_name,
            amount_vnd, original_amount_vnd, discount_percent, voucher_code,
            payment_method, status, qr_url, transfer_content,
            bank_name, bank_account, bank_account_name, expires_at, payos_order_code
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', '', ?, ?, ?, ?, ?, ?)
        """, (
            order_id, order_code, payload.user_id, payload.user_email, payload.user_name,
            plan["id"], plan["code"], plan["name"], 0, original_amount, discount_percent, applied_voucher,
            payload.payment_method, transfer_content, bank_name, bank_account, bank_account_name, expires_at, payos_order_code,
        ))
        conn.commit()
        cursor.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
        saved_order = dict(cursor.fetchone())
        conn.close()
        m._activate_subscription(saved_order, bank_ref=f"VOUCHER_{applied_voucher}_100PCT", voucher_claimed=voucher_already_claimed)
        return {
            "order_id": order_id, "order_code": order_code, "plan_id": plan["id"], "plan_name": plan["name"],
            "plan_code": plan["code"], "amount_vnd": 0, "original_amount_vnd": original_amount,
            "discount_percent": discount_percent, "voucher_code": applied_voucher, "status": "COMPLETED",
            "instant_activated": True, "transfer_content": transfer_content,
            "bank_info": {"bank_name": bank_name, "account_no": bank_account, "account_name": bank_account_name},
            "qr_url": "", "countdown_seconds": 900, "expires_at": expires_at,
        }

    qr_url = f"https://img.vietqr.io/image/{m.BANK_ID}-{m.BANK_ACCOUNT_NO}-compact2.png?amount={amount}&addInfo=QUIZGEN%20{order_code}&accountName={m.BANK_ACCOUNT_NAME.replace(' ', '%20')}"
    if m.payos_client:
        try:
            from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
            from payos.types import CreatePaymentLinkRequest
            payos_req = CreatePaymentLinkRequest(
                order_code=payos_order_code, amount=amount, description=transfer_content[:25],
                cancel_url=m.FRONTEND_URL, return_url=m.FRONTEND_URL,
            )
            payos_timeout = float(os.getenv("PAYOS_TIMEOUT_SEC", "10.0") or 10.0)
            with ThreadPoolExecutor(max_workers=1) as _pool:
                fut = _pool.submit(m.payos_client.payment_requests.create, payos_req)
                try:
                    payos_res = fut.result(timeout=payos_timeout)
                except FuturesTimeoutError:
                    print(f"[PAYOS WARNING] Quá thời gian chờ PayOS ({payos_timeout}s) cho #{payos_order_code}. Chuyển sang VietQR chuẩn.")
                    payos_res = None
            if payos_res:
                bank_name = "MB Bank (Ngân hàng Quân Đội)"
                bank_account = payos_res.account_number or m.BANK_ACCOUNT_NO
                bank_account_name = payos_res.account_name or m.BANK_ACCOUNT_NAME
                bin_code = payos_res.bin or "970422"
                qr_url = f"https://img.vietqr.io/image/{bin_code}-{bank_account}-compact2.png?amount={amount}&addInfo={transfer_content.replace(' ', '%20')}&accountName={bank_account_name.replace(' ', '%20')}"
                print(f"[PAYOS] Đã sinh mã VietQR PRO PayOS #{payos_order_code} cho {bank_account_name} ({bank_account})")
        except Exception as err:
            print(f"[PAYOS WARNING] Lỗi tạo link PayOS: {err}. Chuyển sang VietQR chuẩn.")

    cursor.execute("""
    INSERT INTO orders (
        id, order_code, user_id, user_email, user_name, plan_id, plan_code, plan_name,
        amount_vnd, original_amount_vnd, discount_percent, voucher_code,
        payment_method, status, qr_url, transfer_content,
        bank_name, bank_account, bank_account_name, expires_at, payos_order_code
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?, ?, ?, ?, ?, ?)
    """, (
        order_id, order_code, payload.user_id, payload.user_email, payload.user_name,
        plan["id"], plan["code"], plan["name"], amount, original_amount, discount_percent, applied_voucher,
        payload.payment_method, qr_url, transfer_content, bank_name, bank_account, bank_account_name, expires_at, payos_order_code,
    ))
    conn.commit()
    conn.close()
    return {
        "order_id": order_id, "order_code": order_code, "plan_id": plan["id"], "plan_name": plan["name"],
        "plan_code": plan["code"], "amount_vnd": amount, "original_amount_vnd": original_amount,
        "discount_percent": discount_percent, "voucher_code": applied_voucher, "status": "PENDING",
        "instant_activated": False, "transfer_content": transfer_content,
        "bank_info": {"bank_name": bank_name, "account_no": bank_account, "account_name": bank_account_name},
        "qr_url": qr_url, "countdown_seconds": 900, "expires_at": expires_at,
    }


@router.get(
    "/orders/history",
    tags=["quanta_tool"],
    description="Lấy lịch sử đơn hàng và giao dịch thanh toán của người dùng.",
)
def get_order_history(
    user_id: Optional[str] = None,
    email: Optional[str] = None,
    status: Optional[str] = None,
    actor: Dict[str, str] = Depends(require_actor),
):
    m = _main()
    if not _is_admin_actor(actor):
        if user_id or email:
            assert_owner_or_admin(actor, owner_user_id=user_id, owner_email=email)
        else:
            user_id = actor.get("user_id") or None
            email = actor.get("email") or None
            if not user_id and not email:
                raise HTTPException(status_code=403, detail="Không xác định được tài khoản xem lịch sử đơn hàng.")
    conn = m.get_db_connection()
    cursor = conn.cursor()
    now_str = m._utc_now_naive().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("UPDATE orders SET status = 'EXPIRED' WHERE status = 'PENDING' AND expires_at IS NOT NULL AND expires_at < ?", (now_str,))
    conn.commit()
    query, params = "SELECT * FROM orders WHERE 1=1", []
    clean_email = email.strip().lower() if email else None
    clean_uid = user_id.strip() if user_id else None
    if clean_uid or clean_email:
        _, cand_uids, _ = m.resolve_canonical_account_ids(clean_uid, email=clean_email, auth_db_path=m.AUTH_DB_PATH, database_url=m.DATABASE_URL)
        valid_uids = [u for u in cand_uids if u]
        if valid_uids and clean_email:
            ph_u = ",".join("?" for _ in valid_uids)
            query += f" AND (user_id IN ({ph_u}) OR LOWER(user_email) = ?)"
            params.extend(valid_uids)
            params.append(clean_email)
        elif valid_uids:
            ph_u = ",".join("?" for _ in valid_uids)
            query += f" AND user_id IN ({ph_u})"
            params.extend(valid_uids)
        elif clean_email:
            query += " AND LOWER(user_email) = ?"
            params.append(clean_email)
    if status and status.upper() != "ALL":
        query += " AND status = ?"
        params.append(status.upper())
    query += " ORDER BY created_at DESC LIMIT 100"
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return {"orders": [dict(r) for r in rows]}


@router.get(
    "/orders/{order_id}/status",
    tags=["quanta_tool"],
    description="Kiểm tra trạng thái thanh toán của đơn hàng nâng cấp gói cước.",
)
def get_order_status(order_id: str, actor: Dict[str, str] = Depends(require_actor)):
    m = _main()
    conn = m.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    conn.close()
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    o = dict(order)
    assert_owner_or_admin(actor, owner_user_id=o.get("user_id"), owner_email=o.get("user_email"))
    now_utc = m._utc_now_naive()
    if o["status"] == "PENDING":
        if check_auto_detect_bank_transfer(o):
            o["status"] = "COMPLETED"
            o["paid_at"] = now_utc.strftime("%Y-%m-%d %H:%M:%S")
        else:
            exp = m._parse_dt_naive(o.get("expires_at"))
            if exp and now_utc > exp:
                conn = m.get_db_connection()
                conn.execute("UPDATE orders SET status = 'EXPIRED' WHERE id = ?", (o["id"],))
                conn.commit()
                conn.close()
                o["status"] = "EXPIRED"
    return {
        "order_id": o["id"], "order_code": o["order_code"], "status": o["status"],
        "amount_vnd": o["amount_vnd"], "plan_name": o["plan_name"], "paid_at": o["paid_at"],
    }


@router.post(
    "/orders/{order_id}/auto-detect",
    tags=["quanta_tool"],
    description="Kích hoạt quét đối soát biến động số dư ngân hàng cho đơn hàng nâng cấp gói cước.",
)
def trigger_auto_detect(order_id: str, actor: Dict[str, str] = Depends(require_actor)):
    m = _main()
    conn = m.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    conn.close()
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    o = dict(order)
    assert_owner_or_admin(actor, owner_user_id=o.get("user_id"), owner_email=o.get("user_email"))
    if o["status"] == "COMPLETED":
        return {"status": "COMPLETED", "message": "Đơn hàng đã hoàn tất trước đó."}
    if check_auto_detect_bank_transfer(o):
        return {"status": "COMPLETED", "message": f"Đã phát hiện biến động số dư {m.BANK_NAME} và kích hoạt gói thành công!"}
    raise HTTPException(
        status_code=400,
        detail=f"Hệ thống chưa ghi nhận biến động số dư cho mã #{o['order_code']} ({o['amount_vnd']:,}đ). Vui lòng chuyển khoản đúng nội dung '{o['transfer_content']}' và đợi 10-30 giây để ngân hàng ghi nhận.",
    )


@router.post("/orders/{order_id}/confirm")
def confirm_order(order_id: str, background_tasks: BackgroundTasks, actor: Dict[str, str] = Depends(require_actor)):
    del background_tasks
    conn = _main().get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    conn.close()
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    o = dict(order)
    assert_owner_or_admin(actor, owner_user_id=o.get("user_id"), owner_email=o.get("user_email"))
    if o["status"] == "COMPLETED":
        return {"message": "Đơn hàng đã được kích hoạt trước đó.", "status": "COMPLETED"}
    if check_auto_detect_bank_transfer(o):
        return {"message": f"Kích hoạt thành công gói {o['plan_name']}!", "order_code": o["order_code"], "status": "COMPLETED", "plan_code": o["plan_code"]}
    raise HTTPException(
        status_code=400,
        detail=f"Chưa nhận được giao dịch chuyển khoản cho đơn hàng #{o['order_code']} ({o['amount_vnd']:,}đ). Vui lòng hoàn tất chuyển khoản trên ứng dụng ngân hàng với đúng nội dung '{o['transfer_content']}'.",
    )
