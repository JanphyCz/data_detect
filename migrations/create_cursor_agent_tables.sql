-- Cursor Agent 助手会话与运行记录
CREATE TABLE IF NOT EXISTS cursor_agent_sessions (
    id BIGSERIAL PRIMARY KEY,
    session_id VARCHAR(32) NOT NULL UNIQUE,
    session_name VARCHAR(200) NOT NULL,
    cursor_agent_id VARCHAR(64),
    repo_url VARCHAR(500),
    repo_branch VARCHAR(120),
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    last_run_status VARCHAR(40),
    context_json TEXT,
    last_message_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    creator VARCHAR(50)
);
CREATE INDEX IF NOT EXISTS idx_cursor_agent_sessions_creator ON cursor_agent_sessions(creator);
CREATE INDEX IF NOT EXISTS idx_cursor_agent_sessions_status ON cursor_agent_sessions(status);

CREATE TABLE IF NOT EXISTS cursor_agent_messages (
    id BIGSERIAL PRIMARY KEY,
    message_id VARCHAR(32) NOT NULL UNIQUE,
    session_id VARCHAR(32) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'USER',
    content_text TEXT,
    content_json TEXT,
    cursor_run_id VARCHAR(64),
    status VARCHAR(20) NOT NULL DEFAULT 'SENT',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    creator VARCHAR(50)
);
CREATE INDEX IF NOT EXISTS idx_cursor_agent_messages_session ON cursor_agent_messages(session_id);

CREATE TABLE IF NOT EXISTS cursor_agent_runs (
    id BIGSERIAL PRIMARY KEY,
    run_id VARCHAR(32) NOT NULL UNIQUE,
    session_id VARCHAR(32) NOT NULL,
    cursor_run_id VARCHAR(64),
    cursor_agent_id VARCHAR(64),
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    prompt_text TEXT,
    result_text TEXT,
    error_message TEXT,
    events_json TEXT,
    security_json TEXT,
    pr_url VARCHAR(500),
    started_at TIMESTAMP,
    ended_at TIMESTAMP,
    duration_ms INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_cursor_agent_runs_session ON cursor_agent_runs(session_id);
CREATE INDEX IF NOT EXISTS idx_cursor_agent_runs_status ON cursor_agent_runs(status);
