# -*- coding: utf-8 -*-
"""Pydantic request schemas for payment-service."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel


class OrderCreateRequest(BaseModel):
    plan_id: str
    user_id: str
    user_email: str
    user_name: str
    payment_method: Optional[str] = "VIETQR"
    voucher_code: Optional[str] = None


class VoucherValidateRequest(BaseModel):
    code: str
    plan_id: Optional[str] = None


class RejectOrderRequest(BaseModel):
    reason: Optional[str] = "Admin từ chối / Hủy đơn hàng"


class PlanCreateRequest(BaseModel):
    code: str
    name: str
    price_vnd: int = 0
    duration_days: int = 30
    max_documents: int = 10
    max_questions_month: int = 500
    max_exams_month: int = 50
    token_limit: int = 200000
    max_upload_mb: Optional[int] = None
    upload_burst_2m: Optional[int] = None
    upload_hourly: Optional[int] = None
    allow_qti_export: bool = True
    allow_full_bloom: bool = True
    features: Optional[List[str]] = None
    is_popular: bool = False
    is_active: bool = True


class PlanUpdateRequest(BaseModel):
    name: Optional[str] = None
    price_vnd: Optional[int] = None
    duration_days: Optional[int] = None
    max_documents: Optional[int] = None
    max_questions_month: Optional[int] = None
    max_exams_month: Optional[int] = None
    token_limit: Optional[int] = None
    max_upload_mb: Optional[int] = None
    upload_burst_2m: Optional[int] = None
    upload_hourly: Optional[int] = None
    allow_qti_export: Optional[bool] = None
    allow_full_bloom: Optional[bool] = None
    features: Optional[List[str]] = None
    is_popular: Optional[bool] = None
    is_active: Optional[bool] = None
