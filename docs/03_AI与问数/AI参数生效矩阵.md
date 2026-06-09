# AI参数生效矩阵（当前代码基线）

更新时间：2026-05-09  
适用范围：除“AI智能对话问数”外的表级AI、代码字段AI复核，以及AI问数（local/provider）链路。  
目标：明确“参数在哪里维护、谁优先生效、最终兜底是什么”。

* * *

## 1\. 总体规则（先看）

1.  `.env` 只维护共用参数：
    -   `enabled / api_key / model / temperature / endpoint`
2.  非共用运行参数（`timeout_sec/retry/max_tokens` 等）：
    -   主维护面：Agent/Skill/Provider 页面配置（数据库）
    -   代码仍保留固定兜底默认（非 `.env`）
3.  同一参数的优先级（高 -> 低）：
    -   调用入参显式指定
    -   Agent/Skill/Step/Provider 的 `runtime_config`（或对应表字段）
    -   代码固定默认值

* * *

## 2\. 共用参数（.env 生效）

| 参数 | 维护位置 | 生效范围 | 备注 |
| --- | --- | --- | --- |
| `TABLE_TYPE_AI_ENABLED` | `.env` | 全部AI调用总开关 | 关闭后大部分AI链路直接 `DISABLED/SKIPPED` |
| `TABLE_TYPE_AI_API_KEY` | `.env` | OpenAI兼容调用 | HTTP鉴权头统一使用 |
| `TABLE_TYPE_AI_MODEL` | `.env` | OpenAI兼容调用 | Agent页面不作为最终模型来源 |
| `TABLE_TYPE_AI_OPENAI_URL` | `.env` | OpenAI兼容调用 | 为空时AI链路不可用 |
| `TABLE_TYPE_AI_TEMPERATURE` | `.env` | 全部OpenAI兼容调用 | 页面 runtime\_config 中的 temperature 会被忽略 |
| `DIFY_BASE_URL` / `DIFY_API_KEY` / `DIFY_RESPONSE_MODE` | `.env` + Provider | AI问数走 Dify provider 时 | provider 的 endpoint/auth 优先，env 提供基础密钥来源 |

代码入口：`config.py`、`app/main.py`、`app/handlers/ai_ask_handlers.py`

* * *

## 3\. 非共用运行参数（不在 .env 维护）

以下参数已从 `.env/.env.example` 移除，不再作为可维护入口：

-   `TABLE_TYPE_AI_TIMEOUT_SEC`
-   `TABLE_TYPE_AI_RETRY`
-   `TABLE_ANALYSIS_AI_TIMEOUT_SEC`
-   `TABLE_ANALYSIS_AI_RETRY`
-   `STANDARD_MATCH_AI_RECHECK_MAX_TOKENS`
-   `TABLE_ANALYSIS_MAX_TOKENS`
-   `TABLE_ANALYSIS_REPAIR_MAX_TOKENS`
-   `TABLE_BUSINESS_SEMANTIC_MAX_TOKENS`
-   `DIFY_TIMEOUT_SEC`
-   `DIFY_RETRY`

当前兜底值（代码固定，主流程内部常量）：

-   `AI_RUNTIME_FALLBACK_TIMEOUT_SEC=500`
-   `AI_RUNTIME_FALLBACK_RETRY=2`
-   `AI_RUNTIME_FALLBACK_STANDARD_RECHECK_MAX_TOKENS=4000`
-   `AI_RUNTIME_FALLBACK_ANALYSIS_MAX_TOKENS=6400`
-   `AI_RUNTIME_FALLBACK_ANALYSIS_REPAIR_MAX_TOKENS=4800`
-   `AI_RUNTIME_FALLBACK_BUSINESS_SEMANTIC_MAX_TOKENS=8000`
-   `Dify fallback: timeout=1200, retry=1`

代码位置：`app/main.py` 顶部常量区、`config.py`。

* * *

## 4\. Agent 级生效矩阵（表级AI + 代码字段AI复核）

### 4.1 `standard_match_recheck`（代码字段语义复核）

-   主维护：`Agent与Prompt -> standard_match_recheck -> runtime_config`
-   关键键：`timeout_sec/retry/max_tokens`
-   生效顺序：
    1.  Agent runtime\_config
    2.  代码固定默认（见第3节）
-   额外开关：
    -   `STANDARD_MATCH_AI_RECHECK_ENABLED`（env）
    -   `STANDARD_MATCH_AI_RECHECK_MIN_RATE/MIN_CONF/...`（env，属于策略阈值，非运行时超时参数）

### 4.2 `table_type_classifier`（表类型）

-   主维护：Agent runtime\_config
-   键：`timeout_sec/retry/max_tokens`
-   模型/温度：来自 `.env`

### 4.3 `lifecycle_classifier`（生命周期）

-   主维护：Agent runtime\_config
-   键：`timeout_sec/retry/max_tokens`
-   置信度阈值：
    -   `LIFECYCLE_AI_PRIMARY_MIN_CONF`
    -   `LIFECYCLE_REVIEW_MIN_CONF` （均为 env 策略参数）

### 4.4 `table_analysis_reporter`（综合分析报告）

-   主维护：Agent runtime\_config
-   键：`timeout_sec/retry/max_tokens`
-   失败会走 JSON 修复与回退链路

### 4.5 `table_analysis_json_repair`（JSON修复）

-   主维护：Agent runtime\_config
-   键：`timeout_sec/retry/max_tokens`

### 4.6 `table_business_semantic`（业务语义注释）

-   主维护：Agent runtime\_config
-   键：`timeout_sec/retry/max_tokens`
-   功能开关：
    -   `TABLE_BUSINESS_SEMANTIC_ENABLED`（env）
    -   `TABLE_BUSINESS_SEMANTIC_TIMEOUT_SEC`（env）
    -   `TABLE_BUSINESS_SEMANTIC_MAX_TOKENS`（env）

### 4.7 表级综合分析报告 HTML 导出

-   页面入口：`表级数据探查 -> 表级探查报告`（单表「导出HTML」、列表勾选「导出HTML报告」）
-   单表：`GET /api/v1/probe/table-level-report/analysis/export`（参数同 analysis 查询：`source_id` + `table_id/table_name`）
-   批量：`POST /api/v1/probe/table-level-report/analysis/export-batch`（body：`{ items: [{ source_id, table_id, table_name? }] }`）
-   批量上限：100 张表/次；无报告内容的项自动跳过，响应头 `X-Export-Included-Count` / `X-Export-Skipped-Count` 反馈统计
-   渲染实现：`app/table_analysis_report_html.py`（样式对齐前端弹窗 `renderAnalysisReportRich`）

* * *

## 5\. AI问数（AiAsk）参数生效矩阵

## 5.1 Agent Prompt 资产（`ai_agent_prompt_assets`）

-   页面：`Agent与Prompt -> Agent编排与编辑（表格视图）`
-   可维护：`runtime_config`（可编辑）
-   典型键：
    -   `timeout_sec/retry/max_tokens/response_format`
    -   `question_table_scope_*`
    -   `payload_*_limit`
-   特殊规则：
    -   `model/temperature` 在页面侧会被剔除，最终由 `.env` 控制

## 5.2 Skill / Skill Step（`ai_ask_skills` / `ai_ask_skill_steps`）

-   页面：`Skill配置（第二阶段）`
-   可维护：
    -   Skill `runtime_config`
    -   Step `runtime_config`
    -   Step `timeout_sec/retry_count`
-   用途：
    -   控制各 skill 业务步骤规模、阈值、部分超时重试语义

## 5.3 Provider（`ai_agent_providers`）

-   页面：`执行引擎配置`
-   可维护：
    -   `timeout_sec/retry_count/endpoint/auth/...`
-   Dify 调用优先级：
    1.  Provider 表内 `timeout_sec/retry_count`
    2.  AiAskHandler 初始化默认 `1200/1`

## 5.4 Binding（`ai_ask_skill_provider_bindings`）

-   页面：`Skill -> 绑定`
-   作用：
    -   决定是否走 provider（如 dify）还是 local
    -   决定请求模板/响应映射
-   生效前提：
    -   binding `ACTIVE` 且 provider `enabled=true`

* * *

## 6\. 各链路最终“谁说了算”

### 6.1 表级AI/代码字段AI（main.py）

1.  `.env`：`enabled/api/model/temperature/openai_url`
2.  Agent runtime\_config：`timeout/retry/max_tokens`
3.  代码固定默认：仅兜底

### 6.2 AI问数 local（ai\_ask\_handlers.py）

1.  `.env`：`enabled/api/model/temperature/openai_url`
2.  Agent runtime\_config（ai\_ask\_chat\_analyst / ai\_ask\_asset\_analyst）
3.  Skill/Step runtime\_config
4.  AiAskHandler 初始化默认（兜底）

### 6.3 AI问数 provider（Dify）

1.  Skill binding（是否走 provider）
2.  Provider 配置（timeout/retry/endpoint/auth）
3.  AiAskHandler provider 默认（1200/1 兜底）
4.  provider 异常时自动降级 local

* * *

## 7\. 运维检查清单（建议）

1.  先确认当前任务走的是 `local` 还是 `provider`。
2.  再确认对应 Agent/Skill/Provider 的 runtime\_config 是否已发布并生效。
3.  不再通过 `.env` 调 `timeout/retry/max_tokens`。
4.  若“参数改了不生效”，优先查：
    -   是否命中正确 agent\_code / skill\_code
    -   binding 是否 ACTIVE
    -   provider 是否 enabled
    -   日志是否显示已降级 local

* * *

## 8\. 代码定位（便于追踪）

-   全局与兜底：`config.py`、`app/main.py`
-   表级AI调用：`app/main.py` 中 `_load_ai_agent_runtime_config` 与各 `_infer_*_with_ai`
-   AI问数：`app/handlers/ai_ask_handlers.py`
    -   Agent/Skill/Step 配置读取与过滤
    -   Provider 调用与降级
    -   runtime\_config 有效键裁剪与 `effective_runtime_config` 输出
