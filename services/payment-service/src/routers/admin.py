# -*- coding: utf-8 -*-
"""Admin overview, manual order approval/rejection, and revenue breakdown endpoints."""

from __future__ import annotations

import json
import sys
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException

from ..auth import require_admin_actor
from ..payment_helpers import _enrich_plan_upload_fields
from ..schemas import RejectOrderRequest

router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.get("/admin/overview")
def get_payment_admin_overview(_admin: Dict[str, str] = Depends(require_admin_actor)):
    m = _main()
    conn = m.get_db_connection()
    cursor = conn.cursor()
    now_str = m._utc_now_naive().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("UPDATE orders SET status = 'EXPIRED' WHERE status = 'PENDING' AND expires_at IS NOT NULL AND expires_at < ?", (now_str,))
    conn.commit()
    cursor.execute("SELECT COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN amount_vnd ELSE 0 END), 0) FROM orders WHERE status = 'COMPLETED'")
    total_revenue = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM orders")
    total_orders = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'COMPLETED'")
    completed_orders = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'PENDING'")
    pending_orders = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'EXPIRED'")
    expired_orders = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'CANCELLED'")
    cancelled_orders = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(DISTINCT user_id) FROM subscriptions WHERE status = 'active'")
    active_subscribers = cursor.fetchone()[0]
    cursor.execute("""
    SELECT p.*, COUNT(s.id) as subscriber_count
    FROM plans p
    LEFT JOIN subscriptions s ON p.id = s.plan_id AND s.status = 'active'
    GROUP BY p.id
    ORDER BY p.price_vnd ASC
    """)
    plans = []
    for r in cursor.fetchall():
        p = dict(r)
        p["features"] = json.loads(p["features_json"]) if p.get("features_json") else []
        _enrich_plan_upload_fields(p)
        plans.append(p)
    cursor.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 100")
    recent_orders = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return {
        "kpis": {
            "totalRevenueVnd": total_revenue,
            "totalOrders": total_orders,
            "completedOrders": completed_orders,
            "pendingOrders": pending_orders,
            "expiredOrders": expired_orders,
            "cancelledOrders": cancelled_orders,
            "activeSubscribers": active_subscribers,
        },
        "plans": plans,
        "orders": recent_orders,
    }


@router.post("/admin/orders/{order_id}/approve")
def admin_approve_order(order_id: str, _admin: Dict[str, str] = Depends(require_admin_actor)):
    m = _main()
    conn = m.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    conn.close()
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    o = dict(order)
    if o["status"] == "COMPLETED":
        return {"status": "COMPLETED", "message": "Đơn hàng này đã được kích hoạt trước đó."}
    m._activate_subscription(o, bank_ref="ADMIN_MANUAL_APPROVE")
    return {
        "status": "COMPLETED",
        "message": f"Admin đã duyệt thành công đơn hàng #{o['order_code']}. Gói {o['plan_name']} đã được kích hoạt!",
        "order_code": o["order_code"],
        "plan_code": o["plan_code"],
    }


@router.post("/admin/orders/{order_id}/reject")
def admin_reject_order(order_id: str, payload: Optional[RejectOrderRequest] = None, _admin: Dict[str, str] = Depends(require_admin_actor)):
    reason = (payload.reason if payload and payload.reason else "Admin từ chối / Hủy đơn hàng").strip()
    conn = _main().get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    if not order:
        conn.close()
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    o = dict(order)
    if o["status"] == "COMPLETED":
        conn.close()
        raise HTTPException(status_code=400, detail="Không thể hủy đơn hàng đã hoàn tất thanh toán.")
    cursor.execute(
        "UPDATE orders SET status = 'CANCELLED', cancel_reason = ?, expires_at = CURRENT_TIMESTAMP WHERE id = ? OR order_code = ?",
        (reason, order_id, order_id),
    )
    cursor.execute("UPDATE subscriptions SET status = 'cancelled' WHERE user_id = ? AND status = 'pending'", (o["user_id"],))
    conn.commit()
    conn.close()
    return {
        "status": "CANCELLED",
        "message": f"Đã từ chối / hủy đơn hàng #{o['order_code']}.",
        "order_code": o["order_code"],
        "cancel_reason": reason,
    }


@router.get("/admin/revenue-breakdown")
def get_revenue_breakdown(_admin: Dict[str, str] = Depends(require_admin_actor)):
    m = _main()
    conn = m.get_db_connection()
    cursor = conn.cursor()
    now_str = m._utc_now_naive().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("UPDATE orders SET status = 'EXPIRED' WHERE status = 'PENDING' AND expires_at IS NOT NULL AND expires_at < ?", (now_str,))
    conn.commit()
    cursor.execute("""
        SELECT
            COUNT(*),
            COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN amount_vnd ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN 1 ELSE 0 END), 0)
        FROM orders WHERE status = 'COMPLETED'
    """)
    comp_row = cursor.fetchone()
    total_completed = comp_row[0] if comp_row else 0
    total_revenue = comp_row[1] if comp_row else 0
    paid_completed = comp_row[2] if comp_row else 0
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'EXPIRED'")
    total_expired = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'PENDING'")
    total_pending = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'CANCELLED'")
    total_cancelled = cursor.fetchone()[0]
    aov = round(total_revenue / paid_completed, 2) if paid_completed > 0 else 0
    cursor.execute("""
        SELECT plan_code, plan_name, COUNT(*) as order_count,
               COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN amount_vnd ELSE 0 END), 0) as subtotal
        FROM orders WHERE status = 'COMPLETED'
        GROUP BY plan_code, plan_name
    """)
    by_plan = [{"planCode": r[0], "planName": r[1], "orderCount": r[2], "subtotalVnd": r[3]} for r in cursor.fetchall()]
    cursor.execute("""
        SELECT DATE(paid_at) as pay_date, COUNT(*),
               COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN amount_vnd ELSE 0 END), 0)
        FROM orders WHERE status = 'COMPLETED' AND paid_at IS NOT NULL
        GROUP BY DATE(paid_at) ORDER BY pay_date DESC LIMIT 7
    """)
    daily_trends = [{"date": r[0], "orders": r[1], "revenueVnd": r[2]} for r in cursor.fetchall()]
    conn.close()
    return {
        "status": "success",
        "totalRevenueVnd": total_revenue,
        "totalCompletedOrders": total_completed,
        "totalExpiredOrders": total_expired,
        "totalPendingOrders": total_pending,
        "totalCancelledOrders": total_cancelled,
        "averageOrderValueVnd": aov,
        "byPlan": by_plan,
        "dailyTrends": daily_trends,
    }
