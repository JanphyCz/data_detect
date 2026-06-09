-- 添加 table_name 和 field_name 字段到 data_quality_results 表
-- 执行时间: 2026-03-23

-- 添加 table_name 字段
ALTER TABLE data_quality_results 
ADD COLUMN IF NOT EXISTS table_name VARCHAR(100);

-- 添加 field_name 字段
ALTER TABLE data_quality_results 
ADD COLUMN IF NOT EXISTS field_name VARCHAR(100);

-- 添加注释
COMMENT ON COLUMN data_quality_results.table_name IS '表名';
COMMENT ON COLUMN data_quality_results.field_name IS '字段名';
