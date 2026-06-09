-- 代码字段探查功能数据库表结构（修订版）
-- 创建时间: 2026-03-25
-- 注意：探查任务表已改为使用 probe_tasks 表（task_type='code_field'）

-- 1. 代码字段探查结果表（使用 probe_tasks 表存储任务信息）
CREATE TABLE IF NOT EXISTS code_field_probe_results (
    id BIGSERIAL PRIMARY KEY,
    task_id VARCHAR(32),
    database_name VARCHAR(100),
    table_name VARCHAR(200),
    params_config TEXT,
    field_name VARCHAR(100) NOT NULL,
    data_type VARCHAR(50),
    is_nullable BOOLEAN DEFAULT TRUE,
    probe_result VARCHAR(20),
    result_sub_type VARCHAR(30),
    enum_count INTEGER DEFAULT 0,
    enum_samples TEXT,
    judgment_details TEXT,
    standard_code_match TEXT,
    total_count BIGINT DEFAULT 0,
    distinct_count BIGINT DEFAULT 0,
    probed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE code_field_probe_results IS '代码字段探查结果表';
COMMENT ON COLUMN code_field_probe_results.task_id IS '关联探查任务ID';
COMMENT ON COLUMN code_field_probe_results.database_name IS '目标数据库名称';
COMMENT ON COLUMN code_field_probe_results.table_name IS '目标表名称';
COMMENT ON COLUMN code_field_probe_results.params_config IS '探查参数配置';
COMMENT ON COLUMN code_field_probe_results.probe_result IS '判定结果: CODE_FIELD/NOT_CODE_FIELD/SUSPECT_CODE_FIELD';
COMMENT ON COLUMN code_field_probe_results.result_sub_type IS '判定子类型';
COMMENT ON COLUMN code_field_probe_results.enum_samples IS '枚举值样本';
COMMENT ON COLUMN code_field_probe_results.judgment_details IS '判定依据明细';
COMMENT ON COLUMN code_field_probe_results.standard_code_match IS '标准代码匹配结果';

-- 2. 枚举值详情表
CREATE TABLE IF NOT EXISTS code_field_enum_values (
    id BIGSERIAL PRIMARY KEY,
    result_id BIGINT,
    enum_value TEXT,
    value_count BIGINT DEFAULT 0,
    value_frequency DECIMAL(10,4) DEFAULT 0,
    value_length INTEGER DEFAULT 0,
    value_type VARCHAR(20),
    FOREIGN KEY (result_id) REFERENCES code_field_probe_results(id) ON DELETE CASCADE
);

COMMENT ON TABLE code_field_enum_values IS '枚举值详情表';
COMMENT ON COLUMN code_field_enum_values.value_type IS '值类型: NUMERIC/LETTER/ALPHANUMERIC/CHINESE/OTHER';

-- 3. 规则配置表
CREATE TABLE IF NOT EXISTS code_field_rules_config (
    id BIGSERIAL PRIMARY KEY,
    rule_category VARCHAR(50),
    rule_code VARCHAR(50) UNIQUE NOT NULL,
    rule_name VARCHAR(100),
    rule_params TEXT,
    is_enabled BOOLEAN DEFAULT TRUE,
    priority INTEGER DEFAULT 0,
    version VARCHAR(20),
    effective_time TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE code_field_rules_config IS '规则配置表';
COMMENT ON COLUMN code_field_rules_config.rule_category IS '规则类别: BASIC/EXCLUDE/RECOGNIZE';
COMMENT ON COLUMN code_field_rules_config.rule_params IS '规则参数';

-- 4. 标准代码信息表（码表主表）
CREATE TABLE IF NOT EXISTS standard_code_info (
    id BIGSERIAL PRIMARY KEY,
    code_table_id VARCHAR(32) UNIQUE NOT NULL,
    category VARCHAR(100),
    code_name VARCHAR(200) NOT NULL,
    english_name VARCHAR(200),
    encoding_rule VARCHAR(500),
    description TEXT,
    standard_status VARCHAR(20),
    item_count INTEGER DEFAULT 0,
    creator VARCHAR(100),
    is_enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE standard_code_info IS '标准代码信息表（码表主表）';
COMMENT ON COLUMN standard_code_info.code_table_id IS '码表ID';
COMMENT ON COLUMN standard_code_info.category IS '所属目录';
COMMENT ON COLUMN standard_code_info.code_name IS '代码类型名称（如：性别）';
COMMENT ON COLUMN standard_code_info.english_name IS '英文名称';
COMMENT ON COLUMN standard_code_info.encoding_rule IS '编码规则';
COMMENT ON COLUMN standard_code_info.standard_status IS '标准状态: 国标/行标/企标/地方标准';

-- 5. 标准代码项表
CREATE TABLE IF NOT EXISTS standard_code_items (
    id BIGSERIAL PRIMARY KEY,
    code_table_id VARCHAR(32) NOT NULL,
    code_type VARCHAR(200),
    code_value VARCHAR(100) NOT NULL,
    code_name VARCHAR(200),
    parent_code VARCHAR(100),
    code_description TEXT,
    sort_order INTEGER DEFAULT 0,
    is_enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (code_table_id) REFERENCES standard_code_info(code_table_id) ON DELETE CASCADE
);

COMMENT ON TABLE standard_code_items IS '标准代码项表';
COMMENT ON COLUMN standard_code_items.code_table_id IS '关联码表ID';
COMMENT ON COLUMN standard_code_items.code_type IS '代码类型（如：性别）';
COMMENT ON COLUMN standard_code_items.code_value IS '代码编号（如：01）';
COMMENT ON COLUMN standard_code_items.code_name IS '代码项名称';
COMMENT ON COLUMN standard_code_items.parent_code IS '父级代码项';

-- 创建索引
CREATE INDEX IF NOT EXISTS idx_cf_probe_results_task ON code_field_probe_results(task_id);
CREATE INDEX IF NOT EXISTS idx_cf_enum_values_result ON code_field_enum_values(result_id);
CREATE INDEX IF NOT EXISTS idx_std_code_items_table ON standard_code_items(code_table_id);
CREATE INDEX IF NOT EXISTS idx_std_code_items_value ON standard_code_items(code_value);

-- 如果 code_field_probe_results 表已存在但缺少字段，执行以下ALTER语句
DO $$
BEGIN
    -- 添加缺失的列（如果不存在）
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'code_field_probe_results' AND column_name = 'database_name') THEN
        ALTER TABLE code_field_probe_results ADD COLUMN database_name VARCHAR(100);
    END IF;

    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'code_field_probe_results' AND column_name = 'table_name') THEN
        ALTER TABLE code_field_probe_results ADD COLUMN table_name VARCHAR(200);
    END IF;

    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'code_field_probe_results' AND column_name = 'params_config') THEN
        ALTER TABLE code_field_probe_results ADD COLUMN params_config TEXT;
    END IF;

    -- 删除外键约束（如果存在且引用了 code_field_probe_tasks）
    IF EXISTS (SELECT 1 FROM information_schema.table_constraints WHERE constraint_name = 'code_field_probe_results_task_id_fkey') THEN
        ALTER TABLE code_field_probe_results DROP CONSTRAINT code_field_probe_results_task_id_fkey;
    END IF;

    -- 标准代码项表补齐代码类型列并回填
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'standard_code_items')
       AND NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'standard_code_items' AND column_name = 'code_type') THEN
        ALTER TABLE standard_code_items ADD COLUMN code_type VARCHAR(200);
    END IF;

    IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'standard_code_items' AND column_name = 'code_type') THEN
        UPDATE standard_code_items i
        SET code_type = s.code_name
        FROM standard_code_info s
        WHERE i.code_table_id = s.code_table_id
          AND (i.code_type IS NULL OR BTRIM(i.code_type) = '');
    END IF;
END $$;
