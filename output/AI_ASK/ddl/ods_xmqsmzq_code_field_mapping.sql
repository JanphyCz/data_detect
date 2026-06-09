-- ODS 代码字段映射码表（招投中标模型）
-- DWD 通过 field_name + code_value 关联，禁止在 DWD SQL 内硬编码 VALUES 码表

CREATE TABLE IF NOT EXISTS ods_xmqsmzq_code_field_mapping (
    field_name      VARCHAR(64)   NOT NULL,
    field_name_cn   VARCHAR(200),
    context_field   VARCHAR(64)   NOT NULL DEFAULT '',
    context_value   VARCHAR(100)  NOT NULL DEFAULT '',
    code_value      VARCHAR(100)  NOT NULL,
    code_name       TEXT,
    code_table_id   VARCHAR(32),
    source_type     VARCHAR(50)   NOT NULL DEFAULT 'standard_code',
    sort_order      INTEGER       DEFAULT 0,
    is_enabled      BOOLEAN       NOT NULL DEFAULT TRUE,
    etl_time        TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (field_name, context_field, context_value, code_value)
);

COMMENT ON TABLE ods_xmqsmzq_code_field_mapping IS '招投中标 ODS 代码映射码表；数据来自 standard_code_info/items';
COMMENT ON COLUMN ods_xmqsmzq_code_field_mapping.field_name IS '源字段英文名，与 CG 表列名一致';
COMMENT ON COLUMN ods_xmqsmzq_code_field_mapping.context_field IS '条件字段名；空串表示无上下文（如 zhaobiaofangshi）';
COMMENT ON COLUMN ods_xmqsmzq_code_field_mapping.context_value IS '条件字段取值；如 fabaotype 映射时取 projectjiaoyitype 码';
COMMENT ON COLUMN ods_xmqsmzq_code_field_mapping.code_value IS '代码原值';
COMMENT ON COLUMN ods_xmqsmzq_code_field_mapping.code_name IS '代码中文名称（DWD *_desc 来源）';

CREATE INDEX IF NOT EXISTS idx_ods_xmqsmzq_code_map_field
    ON ods_xmqsmzq_code_field_mapping (field_name)
    WHERE is_enabled;

-- 自旧版 (field_name, code_value) 升级时执行（新库可忽略）：
-- ALTER TABLE ods_xmqsmzq_code_field_mapping
--     ADD COLUMN IF NOT EXISTS context_field VARCHAR(64) NOT NULL DEFAULT '',
--     ADD COLUMN IF NOT EXISTS context_value VARCHAR(100) NOT NULL DEFAULT '';
-- UPDATE ods_xmqsmzq_code_field_mapping SET context_field = '', context_value = '' WHERE context_field IS NULL;
-- ALTER TABLE ods_xmqsmzq_code_field_mapping DROP CONSTRAINT IF EXISTS ods_xmqsmzq_code_field_mapping_pkey;
-- ALTER TABLE ods_xmqsmzq_code_field_mapping
--     ADD PRIMARY KEY (field_name, context_field, context_value, code_value);
