-- KT-4E: Real idempotent Spring Lucky Money gift claims per (user_id, campaign_id).
CREATE TABLE IF NOT EXISTS admin.spring_gift_claims (
    id SERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    user_email TEXT,
    bonus_tokens BIGINT NOT NULL DEFAULT 0,
    voucher_code TEXT DEFAULT '',
    claimed_at TEXT NOT NULL,
    UNIQUE(user_id, campaign_id)
);

CREATE INDEX IF NOT EXISTS idx_spring_gift_claims_campaign
    ON admin.spring_gift_claims(campaign_id);
