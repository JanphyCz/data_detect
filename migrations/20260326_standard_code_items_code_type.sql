-- 标准代码管理字段对齐修复
-- 目标：确保 standard_code_items 至少包含 代码类型 / 代码编号 / 代码名称 三项

ALTER TABLE IF EXISTS standard_code_items
ADD COLUMN IF NOT EXISTS code_type VARCHAR(200);

COMMENT ON COLUMN standard_code_items.code_type IS '代码类型（如：性别）';
COMMENT ON COLUMN standard_code_items.code_value IS '代码编号（如：01）';

UPDATE standard_code_items i
SET code_type = s.code_name
FROM standard_code_info s
WHERE i.code_table_id = s.code_table_id
  AND (i.code_type IS NULL OR BTRIM(i.code_type) = '');
