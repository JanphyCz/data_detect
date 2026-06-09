-- 更新 data_quality_results 表中 table_name 和 field_name 为空的记录
-- 执行时间: 2026-03-23

-- 从 datasource_tables 表中获取 table_name
UPDATE data_quality_results dqr
SET table_name = (
    SELECT dt.table_name
    FROM datasource_tables dt
    WHERE dt.table_id = dqr.table_id
    LIMIT 1
)
WHERE dqr.table_name IS NULL OR dqr.table_name = '';

-- 从 datasource_fields 表中获取 field_name
UPDATE data_quality_results dqr
SET field_name = (
    SELECT df.field_name
    FROM datasource_fields df
    WHERE df.field_id = dqr.field_id
    LIMIT 1
)
WHERE (dqr.field_name IS NULL OR dqr.field_name = '')
  AND dqr.field_id IS NOT NULL;

-- 对于没有 field_id 的记录，从 check_result JSON 中提取 field_name
UPDATE data_quality_results
SET field_name = check_result::json->>'field_name'
WHERE (field_name IS NULL OR field_name = '')
  AND field_id IS NULL
  AND check_result IS NOT NULL
  AND check_result::text != '';
