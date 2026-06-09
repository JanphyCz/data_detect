# 项目全生命周期 · 模型表 SQL（PG）

- 来源映射：`项目全生命周期-物理模型映射.xlsx`
- 目标 schema：`dm_lifecycle`
- 源 schema：`public`

## 目录

- `ddl/00_create_schema.sql` — 创建 schema
- `ddl/<entity_code>.sql` — 每张逻辑模型表 DDL
- `cleanse/<entity_code>.sql` — 清洗 INSERT…SELECT
- `manifest.json` — 文件清单

## 执行顺序

1. `ddl/00_create_schema.sql`
2. 各 `ddl/*.sql`
3. 各 `cleanse/*.sql`（或改为 CTAS）
