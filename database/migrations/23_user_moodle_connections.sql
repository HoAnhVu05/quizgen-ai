-- Encrypted per-user Moodle/Courses Web Service token links (never stores Moodle password).
CREATE TABLE IF NOT EXISTS exams.user_moodle_connections (
    user_id VARCHAR(100) PRIMARY KEY,
    moodle_url VARCHAR(512) NOT NULL,
    institution_name VARCHAR(200) NOT NULL DEFAULT 'Moodle / Courses',
    moodle_username VARCHAR(150) NOT NULL DEFAULT '',
    auth_method VARCHAR(30) NOT NULL DEFAULT 'credentials',
    ws_token_encrypted TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_moodle_connections_updated_at
    ON exams.user_moodle_connections(updated_at DESC);
