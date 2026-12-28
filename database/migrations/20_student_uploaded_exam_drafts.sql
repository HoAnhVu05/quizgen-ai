-- Migration 20: Create student.study_uploaded_exam_drafts table
-- Idempotent for both fresh PostgreSQL initdb and existing live databases.
CREATE SCHEMA IF NOT EXISTS student;

CREATE TABLE IF NOT EXISTS student.study_uploaded_exam_drafts (
    id VARCHAR(64) PRIMARY KEY,
    group_id VARCHAR(64) NOT NULL,
    lecturer_email VARCHAR(120) NOT NULL,
    file_name VARCHAR(255) NOT NULL DEFAULT '',
    file_ext VARCHAR(16) NOT NULL DEFAULT '',
    file_size INTEGER NOT NULL DEFAULT 0,
    detected_title VARCHAR(255) NOT NULL DEFAULT '',
    questions_json TEXT NOT NULL DEFAULT '[]',
    type_summary_json TEXT NOT NULL DEFAULT '{}',
    question_count INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(24) NOT NULL DEFAULT 'parsed',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_study_uploaded_exam_drafts_group_id
    ON student.study_uploaded_exam_drafts (group_id);

CREATE INDEX IF NOT EXISTS idx_study_uploaded_exam_drafts_lecturer_email
    ON student.study_uploaded_exam_drafts (lecturer_email);

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = 'student'
          AND table_name = 'study_groups'
    ) AND NOT EXISTS (
        SELECT 1
        FROM information_schema.table_constraints
        WHERE constraint_schema = 'student'
          AND table_name = 'study_uploaded_exam_drafts'
          AND constraint_name = 'fk_study_uploaded_exam_drafts_group_id'
    ) THEN
        ALTER TABLE student.study_uploaded_exam_drafts
            ADD CONSTRAINT fk_study_uploaded_exam_drafts_group_id
            FOREIGN KEY (group_id)
            REFERENCES student.study_groups (id)
            ON DELETE CASCADE;
    END IF;
END $$;
