# -*- coding: utf-8 -*-
"""Webhook endpoint for payment-service."""

from __future__ import annotations

import asyncio
import json
import sys

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post("/webhook")
async def payment_webhook(request: Request):
    """Webhook tiếp nhận biến động số dư từ cổng thanh toán (PayOS / SePay / Casso)."""
    raw_bytes = await request.body()
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Payload must be a JSON object")
        print(f"[PAYMENT-WEBHOOK] Received callback: {data}")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    headers_lower = {k.lower(): v for k, v in request.headers.items()}
    return await asyncio.to_thread(_main()._process_payment_webhook_sync, data, headers_lower)
