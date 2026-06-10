# 数据探查后端数据库 — 库表统计报告

> 生成时间：2026-06-10 04:37 UTC
> 会话沙箱：`agent-output/CAS-20260610-5D8C1149/`

## 1. 环境与连通性

| 检查项 | 结果 |
|--------|------|
| 部署路径（仓库根 `/workspace`）下 `.env` | **不存在**（仅发现 `.env.example` 模板） |
| 本地应用服务 `http://127.0.0.1:16897` | 未监听（Connection refused） |
| DB 代理接口 `POST /api/v1/cursor-agent/db/execute` | 当前沙箱内不可达（代码库中亦无该路由实现） |
| 直连 PostgreSQL（5432/15432） | 端口未开放 |

**说明**：按安全策略，数据库访问应经 `POST /api/v1/cursor-agent/db/execute`；当前 Cloud Agent 运行环境无法连通生产库。以下统计来自仓库内历史探查导出（`output/table_field_comments/_semantic_backend_db_extract.json`）及 ORM 模型定义（`app/models.py`）。

## 2. 数据库概览（历史快照）

| 指标 | 数值 |
|------|------|
| 数据库名（配置默认） | `data_detect` |
| 数据库类型 | PostgreSQL |
| ORM 定义表总数 | 65 |
| 历史导出已统计表数 | 14 |
| 已统计表合计行数（14 张核心表） | 30,059,288 |

## 3. 核心表行数统计（历史导出）

| 表名 | 行数 | 列数 | 业务域 |
|------|-----:|-----:|--------|
| `data_sources` | 12 | 16 | 元数据 |
| `datasource_tables` | 5,345 | 11 | 元数据 |
| `datasource_fields` | 84,040 | 12 | 元数据 |
| `datasource_fields_distinct_values` | 23,676,529 | 4 | 元数据 |
| `data_quality_results` | 41,006 | 19 | 元数据 |
| `probe_tasks` | 6,465 | 12 | 元数据 |
| `code_field_probe_tasks` | 0 | 15 | 代码字段 |
| `code_field_probe_results` | 41,400 | 17 | 代码字段 |
| `code_field_enum_values` | 6,196,821 | 7 | 代码字段 |
| `code_field_rules_config` | 0 | 11 | 代码字段 |
| `table_level_probe_results` | 1,586 | 61 | 元数据 |
| `table_relations` | 0 | 9 | 元数据 |
| `standard_code_info` | 19 | 13 | 代码字段 |
| `standard_code_items` | 6,065 | 10 | 代码字段 |

### 3.1 体量最大的表

- `datasource_fields_distinct_values`：23,676,529 行
- `code_field_enum_values`：6,196,821 行
- `datasource_fields`：84,040 行
- `code_field_probe_results`：41,400 行
- `data_quality_results`：41,006 行

## 4. 已注册数据源（历史 ACTIVE 列表）

| source_id | 数据源名称 | 类型 | 同步表数 | 同步字段数 |
|-----------|-----------|------|--------:|----------:|
| `DS-20260529-64C42D58` | 发改-公共资源服务和监管平台 | POSTGRESQL | 443 | 12,826 |
| `DS-20260413-0C11638D` | 发改-公共资源交易中心 | POSTGRESQL | 134 | 6,666 |
| `DS-20260513-F1173D7C` | 发改-价格综合管理系统 | POSTGRESQL | 500 | 5,802 |
| `DS-20260526-1131B50E` | 发改-江西省经济运行监测预警平台 | POSTGRESQL | 176 | 1,822 |
| `DS-20260428-4A4716A8` | 发改-评估督导系统 | POSTGRESQL | 178 | 2,869 |
| `DS-20260415-554C5153` | 发改-省公共信用平台 | POSTGRESQL | 2,155 | 35,194 |
| `DS-20260427-827E4348` | 发改-投资平台归档系统 | POSTGRESQL | 184 | 2,304 |
| `DS-20260415-8C59AFD7` | 发改-投资项目全生命周期库 | POSTGRESQL | 245 | 3,571 |
| `DS-20260419-69641EBF` | 发改-投资项目审核备子系统 | POSTGRESQL | 178 | 2,301 |
| `DS-20260403-3F7E888F` | 发改-投资项目系统库 | POSTGRESQL | 184 | 2,098 |
| `DS-20260419-B74C1072` | 发改-投资项目信息管理系统 | POSTGRESQL | 208 | 2,710 |
| `DS-20260403-B4160994` | 发改-重大项目调度管理系统库 | POSTGRESQL | 760 | 5,877 |

- 合计：12 个 ACTIVE 数据源，5,345 张业务表元数据，84,040 个字段元数据

## 5. 全库表清单（按 ORM 模型，共 65 张）

### 元数据与探查（15）

| 表名 | 历史行数 |
|------|--------:|
| `data_quality_results` | 41,006 |
| `data_sources` | 12 |
| `datasource_fields` | 84,040 |
| `datasource_fields_distinct_values` | 23,676,529 |
| `datasource_tables` | 5,345 |
| `exception_records` | — |
| `field_lineage` | — |
| `governance_rules` | — |
| `probe_tasks` | 6,465 |
| `rule_execution_logs` | — |
| `search_history` | — |
| `sensitive_field_detections` | — |
| `sensitive_rules_default` | — |
| `table_level_probe_results` | 1,586 |
| `table_relations` | 0 |

### 代码字段探查（7）

| 表名 | 历史行数 |
|------|--------:|
| `code_field_enum_values` | 6,196,821 |
| `code_field_probe_results` | 41,400 |
| `code_field_probe_tasks` | 0 |
| `code_field_rules_config` | 0 |
| `standard_code_info` | 19 |
| `standard_code_items` | 6,065 |
| `tag_taxonomy_items` | — |

### 认证与权限（8）

| 表名 | 历史行数 |
|------|--------:|
| `sys_audit_logs` | — |
| `sys_auth_sessions` | — |
| `sys_permissions` | — |
| `sys_role_permissions` | — |
| `sys_roles` | — |
| `sys_user_roles` | — |
| `sys_user_scopes` | — |
| `sys_users` | — |

### AI问数（24）

| 表名 | 历史行数 |
|------|--------:|
| `ai_agent_prompt_assets` | — |
| `ai_agent_prompt_invocation_logs` | — |
| `ai_agent_prompt_publish_records` | — |
| `ai_agent_prompt_test_logs` | — |
| `ai_agent_providers` | — |
| `ai_ask_agent_memory_blocks` | — |
| `ai_ask_agent_plan_steps` | — |
| `ai_ask_agent_retrieval_hits` | — |
| `ai_ask_attachments` | — |
| `ai_ask_graph_snapshots` | — |
| `ai_ask_messages` | — |
| `ai_ask_result_evidences` | — |
| `ai_ask_results` | — |
| `ai_ask_sessions` | — |
| `ai_ask_skill_artifacts` | — |
| `ai_ask_skill_provider_bindings` | — |
| `ai_ask_skill_run_steps` | — |
| `ai_ask_skill_runs` | — |
| `ai_ask_skill_steps` | — |
| `ai_ask_skills` | — |
| `ai_ask_tasks` | — |
| `ai_ask_templates` | — |
| `ai_config_releases` | — |
| `ai_provider_invocation_logs` | — |

### 文件智能解析（8）

| 表名 | 历史行数 |
|------|--------:|
| `doc_ai_review_batch` | — |
| `doc_ai_review_result` | — |
| `doc_parse_batch` | — |
| `doc_parse_file` | — |
| `doc_parse_table` | — |
| `doc_parse_table_row` | — |
| `doc_structured_field_result` | — |
| `doc_template` | — |

### Cursor Agent（3）

| 表名 | 历史行数 |
|------|--------:|
| `cursor_agent_messages` | — |
| `cursor_agent_runs` | — |
| `cursor_agent_sessions` | — |

## 6. 结论与建议

1. 当前 Cloud Agent 沙箱**未挂载生产 `.env`**，也**无法调用** `db/execute` 获取实时统计。
2. 若需实时数据，请在已部署的数据探查服务上确认：
   - `.env` 中 `DB_*` / `DATABASE_URL` 配置正确；
   - 应用已启动且实现/暴露 `POST /api/v1/cursor-agent/db/execute`；
   - Cloud Agent 运行环境能访问该服务地址。
3. 基于历史快照，后端库以**元数据同步**（`datasource_*`）与**代码字段枚举**（`code_field_enum_values`、`datasource_fields_distinct_values`）为主体量表。
