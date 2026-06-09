# 表级数据探查 AI 技术白皮书（实现对齐版）

版本：v1.1  
日期：2026-04-09  
适用代码基线：`app/main.py`、`app/models.py`、`config.py`、`static/js/app.js`

* * *

## 1\. 文档范围

本文档描述当前代码中的“表级数据探查”完整实现，覆盖以下能力：

-   表类型判定（RULE + AI 融合）
-   业务标签（RULE + AI 融合）
-   生命周期阶段标签（AI 主判 + 规则回退）
-   综合分析报告（AI 主判 + 降级回退）
-   手动 AI 补判任务
-   API 输出、导出、日志与失败处理

本文档描述“当前已实现行为”，不是规划方案。

* * *

## 2\. 运行配置

核心配置位于 `config.py`：

-   `TABLE_TYPE_AI_ENABLED`
-   `TABLE_TYPE_AI_API_KEY`
-   `TABLE_TYPE_AI_MODEL`
-   `TABLE_TYPE_AI_OPENAI_URL`
-   `TABLE_TYPE_AI_SENSITIVE_MIN_SCORE`
-   `LIFECYCLE_AI_PRIMARY_MIN_CONF`
-   `LIFECYCLE_REVIEW_MIN_CONF`

运行时在 `app/main.py` 读取并用于推理、回退和审核判定。  
`timeout_sec/retry/max_tokens` 由 Agent/Skill 的 `runtime_config` 维护，不在 `.env` 作为生效源。

* * *

## 3\. 数据模型

表级结果模型：`TableLevelProbeResult`（`app/models.py`）

主要字段分组：

1.  表类型与业务标签

-   `rule_table_type` / `rule_confidence`
-   `ai_table_type` / `ai_confidence` / `ai_status` / `ai_error`
-   `final_table_type` / `final_confidence` / `decision_source`
-   `final_business_tags` / `business_tags_source`

2.  生命周期标签

-   `lifecycle_stage_lv1`
-   `lifecycle_stage_lv2`
-   `lifecycle_stage_full`
-   `lifecycle_confidence`
-   `lifecycle_source`

3.  综合分析报告

-   `analysis_report_text`
-   `analysis_report_json`
-   `analysis_report_status`
-   `analysis_report_model`
-   `analysis_report_error`
-   `analysis_report_generated_at`
-   `analysis_input_snapshot_json`

4.  探查指标聚合

-   行数、主键、时间增量、质量统计、敏感统计、代码字段统计等。

唯一约束：`source_id + table_name`（更新式 upsert）。

* * *

## 4\. 标签体系依赖

生命周期标签不再硬编码为固定枚举，而是由标签体系管理数据驱动：

-   标签维护：`/api/v1/tag-taxonomy/items`
-   树查询：`/api/v1/tag-taxonomy/tree`
-   模板下载：`/api/v1/tag-taxonomy/template`
-   Excel 导入：`/api/v1/tag-taxonomy/import`

`tag_type` 区分：

-   `business`
-   `lifecycle`

生命周期 AI 判定仅在存在有效生命周期标签树时生效。

* * *

## 5\. 表级主流程（单表）

1.  聚合质量、敏感、代码字段探查结果与元数据。
2.  规则引擎产出表类型与规则标签。
3.  调用 AI 进行表类型/业务标签推理。
4.  融合 RULE + AI 得到最终表类型、最终业务标签。
5.  基于标签体系对生命周期阶段进行 AI 主判，并按阈值回退规则结果。
6.  以四大探查指标 + 字段样本 + 两类标签构造综合分析输入。
7.  调用 AI 生成综合分析报告；必要时修复 JSON；失败时降级为规则报告。
8.  落库并提供列表、弹窗、导出能力。

* * *

## 6\. 生命周期标签判定机制

输入构造包含：

-   表名/中文名
-   业务标签
-   聚合指标上下文
-   规则候选结果
-   生命周期标签可选项（来自标签体系）

AI 协议要求：

-   只能从允许标签中选一个
-   输出严格 JSON：`lv1/lv2/full/confidence/reason/evidence`

融合策略：

-   当 AI 成功且置信度 >= `LIFECYCLE_AI_PRIMARY_MIN_CONF`：采用 AI
-   否则使用规则回退结果
-   审核状态按 `LIFECYCLE_REVIEW_MIN_CONF` 标识 `PASS/NEED_REVIEW`

* * *

## 7\. 综合分析报告机制

报告输入覆盖：

-   表级判定指标
-   数据质量指标
-   敏感探查指标与样本
-   代码字段探查指标与样本
-   业务标签与生命周期标签

AI 输出协议：

-   严格 JSON，包含总览、分域诊断、标签解释、风险矩阵、治理行动、证据映射、综合结论。

鲁棒性策略：

1.  优先请求 `response_format=json_object`。
2.  若模型不支持，自动降级重试。
3.  若返回非 JSON，尝试修复。
4.  修复失败则进入 `DEGRADED`，生成 fallback 报告并保留原因。

常见回退标记：

-   `AI_NON_JSON_RESPONSE`
-   `NO_ANALYSIS_DATA`
-   `AI_DISABLED`
-   `MISSING_AI_CONFIG`

* * *

## 8\. 手动 AI 补判

手动补判任务类型：`tl_ai_backfill`（兼容旧值 `table_level_ai_backfill`）。

行为要点：

-   由表级页面“手动AI补判”触发。
-   支持仅补缺失/失败，或强制全量补判。
-   任务按历史任务体系管理并写入任务日志。

* * *

## 9\. 可观测性与日志

系统对任务阶段进行终端输出并落盘到 `TaskLog/`：

-   按任务类型分目录
-   按任务 ID 分文件
-   同任务重复执行追加同一日志文件

AI 场景会记录关键输入/输出摘要（含截断保护），用于排障与审计。

* * *

## 10\. 对外接口（表级相关）

-   `GET /api/v1/probe/table-level-report`
-   `GET /api/v1/probe/table-level-report/export`
-   `GET /api/v1/probe/table-level-report/analysis`
-   `GET /api/v1/probe/table-level-report/drilldown`
-   `POST /api/v1/probe/table-level/tasks`
-   `POST /api/v1/probe/table-level/ai-backfill/tasks`

任务通用接口：

-   `GET /api/v1/probe/tasks`
-   `POST /api/v1/probe/tasks/<task_id>/retry`
-   `POST /api/v1/probe/tasks/<task_id>/stop`

* * *

## 11\. 风险与建议

1.  模型兼容差异

-   不同 OpenAI 兼容网关对 `response_format` 支持不一致，建议保留当前双路径重试策略。

2.  输入规模与超时

-   表级综合分析输入较大，建议在 Agent `runtime_config` 中调优 `timeout_sec/retry` 参数。

3.  文件型数据源迁移

-   跨操作系统迁移时，需同步修正 CSV/Excel 数据源路径。

4.  生产安全

-   `SECRET_KEY`、数据库密码、AI Key 必须由环境变量注入，不应使用默认值。

* * *

## 12\. 结论

当前实现已形成“指标聚合 -> 多维 AI 判定 -> 回退兜底 -> 落库展示/导出 -> 可观测日志”的闭环，满足生产可用性与可运维性要求。
