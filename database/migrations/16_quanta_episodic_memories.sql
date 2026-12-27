-- ====================================================================
-- MIGRATION 16: Quanta v3.4 Episodic Few-Shot Memory (Admin Governance)
-- Schema: ai.quanta_episodic_memories
-- ====================================================================

CREATE TABLE IF NOT EXISTS ai.quanta_episodic_memories (
    id VARCHAR(120) PRIMARY KEY,
    trace_id VARCHAR(120) NULL,
    user_query TEXT NOT NULL,
    domains JSONB NOT NULL DEFAULT '[]'::jsonb,
    route_mode VARCHAR(50) NOT NULL DEFAULT '',
    called_tools JSONB NOT NULL DEFAULT '[]'::jsonb,
    plan_summary TEXT NOT NULL DEFAULT '',
    correction_note TEXT NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    source VARCHAR(40) NOT NULL DEFAULT 'auto_verified',
    quality_score INT NOT NULL DEFAULT 90,
    usage_count INT NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc'),
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc')
);

CREATE INDEX IF NOT EXISTS idx_quanta_episodic_status ON ai.quanta_episodic_memories (status);
CREATE INDEX IF NOT EXISTS idx_quanta_episodic_trace_id ON ai.quanta_episodic_memories (trace_id);
CREATE INDEX IF NOT EXISTS idx_quanta_episodic_created_at ON ai.quanta_episodic_memories (created_at DESC);
