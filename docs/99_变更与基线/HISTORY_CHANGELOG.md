# 项目历史需求变更记录（发布管理版）

> 说明
> 
> 1.  本文档用于归档项目关键需求变更与发布影响范围。
> 2.  版本号使用阶段版本（v2026.04-Rx）便于后续转语义化版本。
> 3.  日期为阶段窗口日期，精确发布时间以实际发布单为准。

## 阶段版本总览

| 版本号 | 日期 | 影响范围 | 回归检查项 |
| --- | --- | --- | --- |
| `v2026.04-R1` | 2026-04-09 ~ 2026-04-10 | 代码治理与重构基线（不改业务行为前提下提升可维护性） | 核心探查流程可用；接口字段不变；主页面与菜单正常 |
| `v2026.04-R2` | 2026-04-10 | 数据库覆盖同步工具修复（字段顺序/长度问题） | 全库覆盖同步可执行；长文本不截断；业务页面数据可读 |
| `v2026.04-R3` | 2026-04-10 ~ 2026-04-11 | RBAC 用户管理体系上线（登录、角色、权限、审计） | 未登录拦截生效；管理员可管用户角色；权限说明可读 |
| `v2026.04-R4` | 2026-04-11 | 标签体系升级（生命周期二级改三级） | 标签树维护正常；表级展示正常；历史数据兼容 |
| `v2026.04-R5` | 2026-04-11 ~ 2026-04-12 | 标签硬编码治理（避免任务覆盖前端维护标签） | 新部署标签可为空；前端维护标签不被覆盖 |
| `v2026.04-R6` | 2026-04-12 | AI 判定增强（标签与生命周期） | 阈值生效；证据链可追溯；低置信结果走复核 |
| `v2026.04-R7` | 2026-04-12 ~ 2026-04-13 | 标准匹配 AI 复核（降低“高匹配率但语义不符”） | 复核参数生效；列表与详情展示复核信息 |
| `v2026.04-R8` | 2026-04-13 | 综合分析报告增强（字段多角度总结） | 报告可展示字段级总结；与探查维度一致 |
| `v2026.04-R9` | 2026-04-13 ~ 2026-04-14 | 日志与任务控制增强（失败任务日志/停止中卡住） | 失败日志可追溯；任务可停止并终态可达 |
| `v2026.04-R10` | 2026-04-14 | 前端交互与安全确认增强（二次确认与报错修复） | 高风险操作二次确认；列表与 Tab 交互正常 |
| `v2026.04-R11` | 2026-04-14 ~ 2026-04-15 | Docker 部署稳定性专项（PG 认证/重启/镜像源） | `docker compose up -d --build` 后服务稳定 |
| `v2026.04-R12` | 2026-04-15 | 字段多角度总结全量覆盖（默认分页+展开全部） | 覆盖全字段；性能可接受；展开收起可用 |

* * *

## 当前关键配置变更（重点关注）

1.  AI 超时配置：`TABLE_TYPE_AI_TIMEOUT_SEC`、`TABLE_ANALYSIS_AI_TIMEOUT_SEC`
2.  标准匹配 AI 复核：`STANDARD_MATCH_AI_RECHECK_*`
3.  Docker/数据库一致性：`POSTGRES_*` 与 `DB_*` 保持一致
4.  远程 PG 访问控制：`POSTGRES_REMOTE_ACCESS_ENABLED`、`POSTGRES_ALLOWED_CLIENT_CIDRS`

* * *

## 每次发版最小回归清单

1.  部署可用性：`docker compose ps` 全服务 `healthy/running`，首页可访问
2.  数据库连通性：应用与客户端工具均可连接
3.  四类探查任务：创建/执行/停止/重跑状态流转正常
4.  综合探查：列表可加载，综合分析报告可打开
5.  字段多角度总结：默认展示与“展开全部”均可用且覆盖全字段
6.  RBAC：未登录拦截、权限生效、管理员页面正常
7.  Excel 导出：元数据/探查结果导出正常且表头无乱码

* * *

## 2026-04-16 增量更新（补充）

-   `deploy.sh`：增强 `POSTGRES_ALLOWED_CLIENT_CIDRS` 解析容错
    -   支持前导逗号、分号、空格/换行分隔
    -   空项忽略、重复项去重、`#` 注释忽略
-   文档补充：
    -   `.env.example` 增加 CIDR 白名单填写规范
    -   `docs/02_部署与运维/DOCKER_REMOTE_DB_AND_SPEED.md` 增加错误示例与推荐写法
    -   `docs/02_部署与运维/DEPLOYMENT.md` 增加远程数据库白名单填写规范
-   目的：避免因 CIDR 列表格式问题导致远程访问配置异常

* * *

## 2026-04-20 Agent与Prompt 子菜单（AI问数专栏）

### 新增功能

-   新增 `AI问数专栏 -> Agent与Prompt`
-   支持 AI 资产治理：
    -   资产总览
    -   Agent/Prompt 检索
    -   详情查看与编辑（Prompt、Schema、Runtime、Guardrail、Tags）
    -   在线测试
    -   发布/回滚
    -   发布记录、测试记录、调用日志

### 后端变更

-   新增模型/表：
    -   `AiAgentPromptAsset` (`ai_agent_prompt_assets`)
    -   `AiAgentPromptPublishRecord` (`ai_agent_prompt_publish_records`)
    -   `AiAgentPromptTestLog` (`ai_agent_prompt_test_logs`)
    -   `AiAgentPromptInvocationLog` (`ai_agent_prompt_invocation_logs`)
-   `AiAskHandler.ensure_schema()` 接入自动建表与默认资产初始化
-   新增接口：
    -   `GET /api/v1/ai-ask/agent-prompts/inventory`
    -   `GET /api/v1/ai-ask/agent-prompts`
    -   `GET /api/v1/ai-ask/agent-prompts/<asset_ref>`
    -   `PUT /api/v1/ai-ask/agent-prompts/<asset_ref>`
    -   `POST /api/v1/ai-ask/agent-prompts/<asset_ref>/test`
    -   `POST /api/v1/ai-ask/agent-prompts/<asset_ref>/publish`
    -   `GET /api/v1/ai-ask/agent-prompts/publish-records`
    -   `GET /api/v1/ai-ask/agent-prompts/test-logs`
    -   `GET /api/v1/ai-ask/agent-prompts/invocation-logs`

### 前端变更

-   新增 `data-page="ai-ask-agent-prompts"`
-   新增页面加载器：`loadAiAskAgentPromptsPage`
-   新增交互：详情/保存/发布/测试/日志

### 验证

-   使用 `D:\Anaconda\python.exe -m py_compile` 校验：
    -   `app/models.py`
    -   `app/handlers/ai_ask_handlers.py`
    -   `app/main.py`

* * *

## 2026-04-24 Agent 可插拔执行引擎（P0）

### 新增能力

-   在 `AI问数专栏 - Agent与Prompt` 中新增执行引擎治理：
    -   Provider 列表/编辑/连通性测试
    -   Skill -> Provider 绑定编辑与发布
    -   Provider 调用日志
    -   配置发布记录

### 后端新增（模型与表）

-   `AiAgentProvider` (`ai_agent_providers`)
-   `AiAskSkillProviderBinding` (`ai_ask_skill_provider_bindings`)
-   `AiProviderInvocationLog` (`ai_provider_invocation_logs`)
-   `AiConfigRelease` (`ai_config_releases`)

### 后端新增 API

-   `GET /api/v1/ai-ask/providers`
-   `PUT /api/v1/ai-ask/providers/<provider_ref>`
-   `POST /api/v1/ai-ask/providers/<provider_ref>/test`
-   `GET /api/v1/ai-ask/skill-bindings`
-   `PUT /api/v1/ai-ask/skill-bindings/<skill_ref>`
-   `POST /api/v1/ai-ask/skill-bindings/<skill_ref>/publish`
-   `GET /api/v1/ai-ask/provider-invocations`
-   `GET /api/v1/ai-ask/config-releases`

### 执行链路改造

-   `execute_task_async` 增加 provider 分流：
    -   绑定为 `ACTIVE` 且 Provider 可用时优先走 provider（P0 支持 `dify`）
    -   provider 失败时自动降级 `local` pipeline
-   provider 结果回写现有 `AiAskResult/AiAskMessage` 结构，并补充 `structured.provider/structured.llm`

### 配置项新增

-   `AGENT_PROVIDER_DEFAULT`
-   `DIFY_BASE_URL`
-   `DIFY_API_KEY`
-   `DIFY_TIMEOUT_SEC`
-   `DIFY_RETRY`
-   `DIFY_RESPONSE_MODE`

### P0 第二批增强（配置真实生效）

-   `request_template` 参与请求构建：
    -   `endpoint/api_path`
    -   `response_mode`
    -   `user_query_template`
    -   `inputs_template / inputs_paths / inputs_keys`
-   `response_mapping` 参与响应提取：
    -   `summary/markdown/model_name/llm_status/error/tokens_input/tokens_output`
    -   支持点路径与下标路径（如 `data.outputs[0].text`）
-   Agent与Prompt 页面新增绑定日志、发布记录和版本回滚入口

### 会话列表排序与筛选增强（智能对话问数）

-   默认排序改为 `created_at DESC`
-   新增筛选：关键词、状态、数据源、创建时间区间
-   后端 `GET /api/v1/ai-ask/sessions` 新增参数：
    -   `keyword`、`status`、`source_id`、`created_from`、`created_to`
    -   `sort_by`（`created_at`/`last_message_at`）、`sort_order`（`asc`/`desc`）
-   前端会话侧栏新增筛选面板与重置能力
