-- 批量执行入口（psql）
-- 用法: psql -h HOST -U USER -d DB -f run_all.sql

\ir ddl/00_create_schema.sql

-- 以下按 manifest.json 顺序执行各表 DDL + 清洗（示例，可用脚本展开）
-- \ir ddl/xiang_mu_ji_ben_xin_xi_biao.sql
-- \ir cleanse/xiang_mu_ji_ben_xin_xi_biao.sql

-- 建议用 generate_sql.py 生成后，由运维按实体分批执行 cleanse/*.sql
