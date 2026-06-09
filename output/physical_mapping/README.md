# 物理模型映射流水线 V2

独立于 `tools/`，基于逻辑模型 Excel 与 `data_detect` 库探查结果生成物理映射。

## 运行

在项目根目录执行：

```bash
# 推荐：规则引擎 + 生成 Cursor Agent 复核包（不调用外部 AI API）
python output/physical_mapping/run_mapping.py

# 深度复核：在 Cursor 中 @ output/物理模型映射-Agent复核包.md，由对话内 Agent 撰写报告
# 说明见 agent_review/README.md

# 可选：无人值守批处理时启用项目 .env 外部 API
python output/physical_mapping/run_mapping.py --use-external-llm
```

## 输入

- `output/项目全生命周期-逻辑模型表结构.xlsx`（工作表「逻辑模型表结构」）
- PostgreSQL：`datasource_tables` / `datasource_fields` / 探查结果表

## 输出

- `output/项目全生命周期-物理模型映射.xlsx`（终版）
- `output/项目全生命周期-物理模型映射-规则初版.xlsx`（规则初版对照）
- `output/物理模型映射-质量摘要.json` / `物理模型映射-质量摘要-v1-rules.json`
- `output/物理模型映射-待复核清单.csv`
- `output/物理模型映射-Agent复核包.md`（供 Cursor Agent 深度复核）
- `output/物理模型映射-复核报告.md`（规则统计模板；Agent 报告建议写 `物理模型映射-复核报告-Agent.md`）
- `output/physical_mapping/intermediate/00_*.json`、`03_*.json`、`04_llm_corrections.json`

## V2 能力

- 实体级**主表裁定** + 字段主域约束（缓解 DC_PROJECT / COM_PROJECT_INFO 混用）
- **模型变更状态**：保留 / 删除-待确认 / 补充-待确认
- 关系分析：PK 使用 `datasource_fields_distinct_values` **全量**（`pk_distinct_count_actual` 可大于 2000）
- 阶段 0 源系统语义画像；**深度复核默认走 Cursor Agent**（`--use-external-llm` 才调外部 API）

## 配置

- `config/scoring_weights.yaml` — 权重与阈值
- `config/sql_generation.yaml` — DDL/清洗 SQL 生成配置

## 生成模型表 SQL（PG）

映射终版 Excel 确认后：

```bash
python output/physical_mapping/generate_sql.py
```

产出目录 `output/physical_mapping/sql/`：

- `ddl/<entity_code>.sql` — 每张逻辑模型表 DDL（schema 默认 `dm_lifecycle`）
- `cleanse/<entity_code>.sql` — `INSERT INTO … SELECT …` 清洗查询（源表默认 `public`）
- `manifest.json` — 清单与可映射字段数

也可在 `run_mapping.py` 跑完后自动生成。
- `config/table_rules.yaml` — 噪声表黑名单、主表覆盖、竣工/VOID 奖惩（Agent 复核落地）
- `config/stage_alignment.yaml` — 逻辑阶段与探查 lifecycle 对齐
- `config/field_ontology.yaml` — 发改核心字段语义簇
