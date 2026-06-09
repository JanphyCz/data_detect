-- 文件智能解析模块表结构
-- 2026-05-21

CREATE TABLE IF NOT EXISTS doc_template (
    template_id VARCHAR(32) PRIMARY KEY,
    template_code VARCHAR(64) UNIQUE NOT NULL,
    template_name VARCHAR(200) NOT NULL,
    category VARCHAR(100),
    status VARCHAR(20) DEFAULT 'ACTIVE',
    version INTEGER DEFAULT 1,
    keywords TEXT,
    field_schema_json TEXT,
    extraction_rules_json TEXT,
    review_prompt TEXT,
    sample_file_path VARCHAR(500),
    description TEXT,
    creator VARCHAR(50),
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_doc_template_status ON doc_template(status);
CREATE INDEX IF NOT EXISTS idx_doc_template_category ON doc_template(category);

CREATE TABLE IF NOT EXISTS doc_parse_batch (
    batch_id VARCHAR(32) PRIMARY KEY,
    batch_name VARCHAR(200),
    status VARCHAR(30) DEFAULT 'PENDING',
    total_files INTEGER DEFAULT 0,
    success_count INTEGER DEFAULT 0,
    failed_count INTEGER DEFAULT 0,
    progress_pct REAL DEFAULT 0,
    template_id VARCHAR(32),
    parse_engine VARCHAR(50),
    auto_match_template BOOLEAN DEFAULT TRUE,
    error_message TEXT,
    creator VARCHAR(50),
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    start_time TIMESTAMP,
    end_time TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_doc_parse_batch_status ON doc_parse_batch(status);
CREATE INDEX IF NOT EXISTS idx_doc_parse_batch_create_time ON doc_parse_batch(create_time);

CREATE TABLE IF NOT EXISTS doc_parse_file (
    file_id VARCHAR(32) PRIMARY KEY,
    batch_id VARCHAR(32) NOT NULL REFERENCES doc_parse_batch(batch_id) ON DELETE CASCADE,
    original_name VARCHAR(500) NOT NULL,
    storage_path VARCHAR(1000) NOT NULL,
    file_type VARCHAR(20),
    file_size BIGINT DEFAULT 0,
    status VARCHAR(30) DEFAULT 'UPLOADED',
    template_id VARCHAR(32),
    template_match_confidence REAL,
    ocr_text TEXT,
    layout_json TEXT,
    extracted_fields_json TEXT,
    parse_meta_json TEXT,
    parse_error TEXT,
    parse_duration_sec REAL DEFAULT 0,
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_doc_parse_file_batch ON doc_parse_file(batch_id);
CREATE INDEX IF NOT EXISTS idx_doc_parse_file_status ON doc_parse_file(status);
CREATE INDEX IF NOT EXISTS idx_doc_parse_file_template ON doc_parse_file(template_id);

CREATE TABLE IF NOT EXISTS doc_ai_review_batch (
    review_batch_id VARCHAR(32) PRIMARY KEY,
    review_name VARCHAR(200),
    source_batch_id VARCHAR(32),
    status VARCHAR(30) DEFAULT 'PENDING',
    total_files INTEGER DEFAULT 0,
    success_count INTEGER DEFAULT 0,
    failed_count INTEGER DEFAULT 0,
    progress_pct REAL DEFAULT 0,
    llm_model VARCHAR(100),
    file_ids_json TEXT,
    error_message TEXT,
    creator VARCHAR(50),
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    start_time TIMESTAMP,
    end_time TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_doc_ai_review_batch_status ON doc_ai_review_batch(status);

CREATE TABLE IF NOT EXISTS doc_ai_review_result (
    result_id VARCHAR(32) PRIMARY KEY,
    file_id VARCHAR(32) NOT NULL,
    review_batch_id VARCHAR(32) NOT NULL REFERENCES doc_ai_review_batch(review_batch_id) ON DELETE CASCADE,
    overall_status VARCHAR(20),
    overall_confidence REAL,
    field_reviews_json TEXT,
    corrected_fields_json TEXT,
    original_fields_json TEXT,
    llm_raw_json TEXT,
    review_error TEXT,
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_doc_ai_review_result_batch ON doc_ai_review_result(review_batch_id);
CREATE INDEX IF NOT EXISTS idx_doc_ai_review_result_file ON doc_ai_review_result(file_id);
