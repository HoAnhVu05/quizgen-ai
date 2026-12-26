-- Migration 19: Persist AI generation job results, config & soft-delete flag (Đợt C3)
-- Idempotent for both PostgreSQL initdb and existing live databases.
SET search_path TO ai, public;

ALTER TABLE ai.generation_jobs
    ADD COLUMN IF NOT EXISTS result_json TEXT,
    ADD COLUMN IF NOT EXISTS pedagogical_prompt TEXT,
    ADD COLUMN IF NOT EXISTS domain VARCHAR(100),
    ADD COLUMN IF NOT EXISTS blueprint_json TEXT,
    ADD COLUMN IF NOT EXISTS is_deleted INTEGER NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_ai_generation_jobs_user_active
    ON ai.generation_jobs (user_id, is_deleted, created_at DESC);
