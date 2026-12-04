-- ====================================================================
-- MIGRATION: 13_payment_service.sql
-- DESCRIPTION: PostgreSQL schema `payments` cho Payment Service (Port 8007)
-- ====================================================================

SET search_path TO payments, public;

CREATE TABLE IF NOT EXISTS payments.plans (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    code TEXT UNIQUE NOT NULL,
    price_vnd INTEGER NOT NULL DEFAULT 0,
    duration_days INTEGER NOT NULL DEFAULT 0,
    max_documents INTEGER NOT NULL DEFAULT 3,
    max_questions_month INTEGER NOT NULL DEFAULT 50,
    max_exams_month INTEGER NOT NULL DEFAULT 2,
    token_limit BIGINT NOT NULL DEFAULT 200000,
    allow_qti_export BOOLEAN NOT NULL DEFAULT FALSE,
    allow_full_bloom BOOLEAN NOT NULL DEFAULT FALSE,
    features_json TEXT,
    is_popular BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payments.subscriptions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    plan_id TEXT NOT NULL,
    plan_code TEXT NOT NULL,
    status TEXT NOT NULL,
    starts_at TIMESTAMP WITH TIME ZONE NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE,
    auto_renew BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payments.orders (
    id TEXT PRIMARY KEY,
    order_code TEXT UNIQUE NOT NULL,
    user_id TEXT NOT NULL,
    user_email TEXT,
    user_name TEXT,
    plan_id TEXT NOT NULL,
    plan_code TEXT NOT NULL,
    plan_name TEXT NOT NULL,
    amount_vnd INTEGER NOT NULL,
    payment_method TEXT NOT NULL DEFAULT 'vietqr',
    status TEXT NOT NULL DEFAULT 'PENDING',
    qr_url TEXT,
    transfer_content TEXT NOT NULL,
    bank_name TEXT,
    bank_account TEXT,
    bank_account_name TEXT,
    paid_at TIMESTAMP WITH TIME ZONE,
    bank_reference TEXT,
    payos_order_code BIGINT,
    cancel_reason TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE
);

CREATE TABLE IF NOT EXISTS payments.user_quotas (
    user_id TEXT PRIMARY KEY,
    plan_code TEXT NOT NULL DEFAULT 'FREE',
    documents_used INTEGER NOT NULL DEFAULT 0,
    questions_used_month INTEGER NOT NULL DEFAULT 0,
    exams_used_month INTEGER NOT NULL DEFAULT 0,
    quota_reset_date TEXT,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payments.webhook_idempotency_logs (
    id SERIAL PRIMARY KEY,
    idempotency_key TEXT UNIQUE NOT NULL,
    order_code TEXT,
    source TEXT,
    status TEXT,
    response_payload TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payments.vouchers (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    discount_percent INTEGER NOT NULL DEFAULT 10,
    max_uses INTEGER NOT NULL DEFAULT 100,
    used_count INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    description TEXT,
    created_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_payments_sub_user ON payments.subscriptions(user_id, status);
CREATE INDEX IF NOT EXISTS idx_payments_orders_user ON payments.orders(user_id, status);
CREATE INDEX IF NOT EXISTS idx_payments_orders_code ON payments.orders(order_code);
