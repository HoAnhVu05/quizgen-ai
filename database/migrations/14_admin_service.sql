-- ====================================================================
-- MIGRATION: 14_admin_service.sql
-- DESCRIPTION: PostgreSQL schema `admin` cho Admin Service (Port 8006)
-- ====================================================================

SET search_path TO admin, public;

CREATE TABLE IF NOT EXISTS admin.admin_audit_logs (
    id VARCHAR(64) PRIMARY KEY,
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actor_email VARCHAR(255) NOT NULL DEFAULT 'admin@uth.edu.vn',
    action VARCHAR(100) NOT NULL,
    detail TEXT NOT NULL,
    severity VARCHAR(20) NOT NULL DEFAULT 'info',
    ip_address VARCHAR(50) DEFAULT '127.0.0.1 (Admin Console)'
);

CREATE TABLE IF NOT EXISTS admin.admin_configs (
    key VARCHAR(100) PRIMARY KEY,
    value TEXT NOT NULL,
    description VARCHAR(255),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS admin.admin_managed_users (
    id VARCHAR(64) PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    academic_title VARCHAR(50) DEFAULT 'TS.',
    university VARCHAR(255) DEFAULT 'Đại học GTVT TP.HCM (UTH)',
    department VARCHAR(255) DEFAULT 'Khoa Công nghệ Thông tin',
    role VARCHAR(50) NOT NULL DEFAULT 'lecturer',
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS admin.user_token_overrides (
    user_id TEXT PRIMARY KEY,
    custom_limit BIGINT,
    bonus_tokens BIGINT NOT NULL DEFAULT 0,
    reset_offset_tokens BIGINT NOT NULL DEFAULT 0,
    note TEXT,
    updated_by TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS admin.token_adjustment_logs (
    id SERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    user_email TEXT,
    action TEXT NOT NULL,
    delta_tokens BIGINT NOT NULL DEFAULT 0,
    note TEXT,
    actor_email TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS admin.admin_copilot_messages (
    id VARCHAR(64) PRIMARY KEY,
    admin_email VARCHAR(255) NOT NULL DEFAULT 'quizgen.ai.team@gmail.com',
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    actions_json TEXT,
    follow_ups_json TEXT,
    recommended_tab VARCHAR(64),
    model VARCHAR(80),
    latency_ms INTEGER,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_admin_audit_ts ON admin.admin_audit_logs(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_token_adj_logs_user ON admin.token_adjustment_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_admin_copilot_email ON admin.admin_copilot_messages(admin_email);
