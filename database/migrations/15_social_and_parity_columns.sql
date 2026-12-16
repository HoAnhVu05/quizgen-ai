-- ====================================================================
-- MIGRATION: 15_social_and_parity_columns.sql
-- DESCRIPTION: Schema `social` (Q-Group, Forum, Bạn bè) & đồng bộ đầy đủ
--              các cột mở rộng giữa SQLite thực tế và PostgreSQL 16.
-- ====================================================================

SET search_path TO public;

-- 1. Schema SOCIAL (thay thế qgroups.json, forum_posts.json, friend_requests.json, qgroup_invitations.json)
CREATE TABLE IF NOT EXISTS social.qgroups (
    id VARCHAR(120) PRIMARY KEY,
    code VARCHAR(100),
    is_direct BOOLEAN NOT NULL DEFAULT FALSE,
    owner_email VARCHAR(255),
    direct_partner_email VARCHAR(255),
    updated_at_ms BIGINT NOT NULL DEFAULT 0,
    payload JSONB NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS social.qgroup_invitations (
    id VARCHAR(120) PRIMARY KEY,
    group_id VARCHAR(120),
    invitee_email VARCHAR(255),
    status VARCHAR(40) DEFAULT 'pending',
    payload JSONB NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS social.friend_requests (
    id VARCHAR(120) PRIMARY KEY,
    sender_email VARCHAR(255),
    receiver_email VARCHAR(255),
    status VARCHAR(40) DEFAULT 'pending',
    payload JSONB NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS social.forum_posts (
    id VARCHAR(120) PRIMARY KEY,
    author_email VARCHAR(255),
    category VARCHAR(80),
    created_at_ms BIGINT NOT NULL DEFAULT 0,
    payload JSONB NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_social_qgroups_direct ON social.qgroups(is_direct, owner_email, direct_partner_email);
CREATE INDEX IF NOT EXISTS idx_social_forum_created ON social.forum_posts(created_at_ms DESC);

-- 2. Đồng bộ cột mở rộng trên auth.users
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS plan_tier TEXT DEFAULT 'FREE';
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'active';
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS lock_type TEXT;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS lock_reason TEXT;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS locked_until TIMESTAMP WITH TIME ZONE;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS locked_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS plan_expires_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS custom_quota_exams INTEGER;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS custom_quota_storage_mb INTEGER;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS bio TEXT;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS staff_id VARCHAR(50);
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS academic_position VARCHAR(100);
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS phone_number VARCHAR(50);
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS office_room VARCHAR(50);
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS primary_subjects TEXT;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS research_interests TEXT;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS faculty VARCHAR(150);
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS custom_permissions_json TEXT;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS deleted_by VARCHAR(100);
ALTER TABLE auth.users ADD COLUMN IF NOT EXISTS delete_reason TEXT;

-- 3. Đồng bộ cột & bảng mở rộng cho documents, exams, ai
ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS file_hash VARCHAR(64);
ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS author_name VARCHAR(100) DEFAULT 'Giảng viên UTH';
ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS is_shared INTEGER DEFAULT 0;
ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS sharing_scope VARCHAR(50) DEFAULT 'private';
ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS is_approved INTEGER DEFAULT 0;
ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS approved_by VARCHAR(100);
ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS approved_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS usage_count INTEGER DEFAULT 0;
ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS ocr_meta_json TEXT;
ALTER TABLE documents.document_chunks ADD COLUMN IF NOT EXISTS images_json TEXT;

ALTER TABLE exams.exams ADD COLUMN IF NOT EXISTS questions_snapshot TEXT;
ALTER TABLE exams.questions ALTER COLUMN correct_answer_id TYPE TEXT;
ALTER TABLE exams.questions ADD COLUMN IF NOT EXISTS has_formula BOOLEAN DEFAULT FALSE;
ALTER TABLE exams.questions ADD COLUMN IF NOT EXISTS image_url TEXT;
ALTER TABLE exams.questions ADD COLUMN IF NOT EXISTS image_caption TEXT;
ALTER TABLE exams.questions ADD COLUMN IF NOT EXISTS created_by VARCHAR(50);
CREATE INDEX IF NOT EXISTS idx_exams_questions_has_formula ON exams.questions(has_formula);
CREATE TABLE IF NOT EXISTS exams.user_workspace_syncs (
    user_id VARCHAR(100) PRIMARY KEY,
    questions_json JSONB,
    exam_meta_json JSONB,
    updated_at_ms BIGINT DEFAULT 0,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ai.job_questions (
    job_id VARCHAR(50) NOT NULL,
    question_id VARCHAR(50) NOT NULL,
    bloom_level VARCHAR(30),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (job_id, question_id)
);

CREATE TABLE IF NOT EXISTS ai.copilot_messages (
    id VARCHAR(80) PRIMARY KEY,
    user_id VARCHAR(120) NOT NULL,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    attachments JSONB,
    actions JSONB,
    suggested_actions JSONB,
    rag_sources JSONB,
    screen VARCHAR(50),
    document_id VARCHAR(80),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_ai_copilot_msg_user ON ai.copilot_messages(user_id, created_at);

CREATE TABLE IF NOT EXISTS ai.user_academic_memories (
    user_id VARCHAR(120) PRIMARY KEY,
    subject_areas JSONB NOT NULL DEFAULT '[]'::jsonb,
    preferred_bloom_ratio JSONB NOT NULL DEFAULT '{}'::jsonb,
    preferred_difficulty VARCHAR(50),
    pedagogical_style TEXT,
    recent_edits JSONB NOT NULL DEFAULT '[]'::jsonb,
    custom_notes JSONB NOT NULL DEFAULT '[]'::jsonb,
    conversation_summary TEXT,
    summarized_until_count INTEGER DEFAULT 0,
    interaction_count INTEGER DEFAULT 0,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ai.ai_token_usage_logs (
    id VARCHAR(80) PRIMARY KEY,
    user_id VARCHAR(120) NOT NULL,
    operation VARCHAR(40) NOT NULL,
    model_name VARCHAR(80),
    prompt_tokens INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    total_tokens INTEGER DEFAULT 0,
    reference_id VARCHAR(80),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_ai_token_usage_user ON ai.ai_token_usage_logs(user_id, created_at);

ALTER TABLE payments.plans ADD COLUMN IF NOT EXISTS max_upload_mb INTEGER;
ALTER TABLE payments.plans ADD COLUMN IF NOT EXISTS upload_burst_2m INTEGER;
ALTER TABLE payments.plans ADD COLUMN IF NOT EXISTS upload_hourly INTEGER;
