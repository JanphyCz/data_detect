# Agent与Prompt 页面功能说明与操作手册

## 1\. 文档目标

本文档用于说明 `AI问数专栏 -> Agent与Prompt` 页面中两块核心能力的作用与维护方式：

1.  `执行引擎配置（Provider）`
2.  `Skill配置（第二阶段）`（含“详情 / 编辑 / 步骤 / 绑定”按钮）

并给出这些配置在后端执行链路中的真实生效点、推荐维护流程与常见问题排查方法。

## 1.1 术语约定（统一口径）

为减少沟通歧义，本文统一使用以下术语：

1.  执行引擎（Provider）：具体执行通道，如 `local`、`dify`。
2.  技能（Skill）：问数业务执行单元，如 `relationship`、`code`、`asset` 等。
3.  技能绑定（Binding）：Skill 与 Provider 的绑定关系与请求/响应适配配置。
4.  发布（Publish）：将当前配置版本设为线上生效版本。
5.  回滚（Rollback）：将配置恢复到历史版本。

## 2\. 总体执行链路（先理解）

用户在“智能对话问数”发起问题后，系统执行顺序如下：

1.  创建 AI 任务（含 `analysis_type`、`skill_code`）。
2.  读取技能绑定（`ai_ask_skill_provider_bindings`）：
    -   仅当绑定 `status=ACTIVE` 且绑定执行引擎可用时，才走外部 Provider。
3.  若绑定为外部执行引擎（当前主要是 `dify`）：
    -   按绑定的请求模板构造请求。
    -   调用执行引擎。
    -   按响应映射解析摘要/正文/模型/状态/token。
4.  若外部执行引擎不可用或调用失败：
    -   自动降级到本地内置技能流程（local pipeline）。
5.  结果落库并写入日志（任务、结果、Skill Run、执行引擎调用日志、配置发布记录等）。

## 3\. 执行引擎配置（Provider）说明

### 3.1 作用

`执行引擎（Provider）` 决定“技能（Skill）最终调用哪个执行通道”：

1.  `local`：本地内置流程（默认可用）
2.  `dify`：远端 Dify 工作流/API（需正确配置地址与密钥）

### 3.2 页面按钮与用途

每个执行引擎行有两个按钮：

1.  `编辑`
2.  `测试`

#### 3.2.1 编辑（Provider）

可维护字段：

1.  `Provider Name`：展示名称
2.  `Endpoint`：API 地址（Dify 必填）
3.  `Auth Type`：`none/bearer/api_key`
4.  `Auth Secret Ref`：密钥引用名（从服务端配置读取，如 `DIFY_API_KEY`）
5.  `Timeout(s)`：执行引擎调用超时
6.  `Retry`：执行引擎重试次数
7.  `Enabled`：是否启用
8.  `Extra Config(JSON)`：附加配置（如 response\_mode 等）

#### 3.2.2 测试（Provider）

用于快速验证连通性与基础调用可用性。  
测试成功不等于业务任务必成功，但能提前发现 endpoint/鉴权/超时等问题。

### 3.3 生效规则

1.  执行引擎自身 `enabled=false` 时，不会被实际任务选中。
2.  执行引擎是否被某个 Skill 使用，不在 Provider 页面决定，而在 `Skill -> 绑定` 页面决定。
3.  Dify 调用时，优先通过 `Auth Secret Ref` 从服务端配置读取密钥；未取到则尝试 `Extra Config` 中的 `api_key`。

## 4\. Skill配置（第二阶段）说明

### 4.1 作用

Skill 是问数能力的“业务执行单元”，例如：

1.  `relationship`
2.  `code`
3.  `asset`
4.  `lineage`
5.  `synonym`
6.  `general`

Skill 决定了任务的分析流程、步骤组织、输入处理和结果结构。

### 4.2 列表区按钮含义

每个 Skill 行有四个按钮：

1.  `详情`
2.  `编辑`
3.  `步骤`
4.  `绑定`

#### 4.2.1 详情

只读查看：

1.  Skill 基础信息
2.  Runtime Config
3.  Output Contract

#### 4.2.2 编辑（Skill）

可编辑内容：

1.  `Skill Name`
2.  `Description`
3.  `Status`（`ACTIVE/DRAFT/INACTIVE`）
4.  `Routing Keywords`（JSON 数组）
5.  `Runtime Config`（JSON 对象）
6.  `Output Contract`（JSON 对象/数组）

> 注意：`Routing Keywords` 当前主要用于配置记录与展示，当前版本不是自动路由主依据。  
> `Output Contract` 当前主要是契约定义，不是强校验拦截器。

#### 4.2.3 步骤（Skill Steps）

用于查看/编辑某个 Skill 下每一步（Step）：

1.  `Step Name`
2.  `Step Order`
3.  `Enabled`
4.  `Timeout(s)`
5.  `Retry Count`
6.  `Runtime Config`

> 重要：当前版本的执行顺序仍由代码内置 pipeline 固定控制；  
> `Step Order/Enabled/Timeout/Retry` 主要用于配置管理与展示，不是完整的流程引擎编排开关。  
> 但 `Step Runtime Config` 中部分键会在对应 pipeline 中真实读取并生效（见 5.2）。

#### 4.2.4 绑定（Skill Provider Binding）

将 Skill 绑定到某个执行引擎（Provider），并维护请求/响应适配：

1.  `Provider`（local/dify）
2.  `Status`（`DRAFT/ACTIVE/INACTIVE/ARCHIVED`）
3.  `Remote App ID / Remote Flow ID`
4.  `Request Template(JSON)`
5.  `Response Mapping(JSON)`
6.  `Default`

操作按钮：

1.  `保存`：保存绑定草稿（版本号递增）
2.  `发布`：将绑定置为 ACTIVE，并生成发布记录
3.  `日志`：查看调用日志、发布记录，并可回滚到历史版本

## 5\. 参数生效矩阵（重点）

### 5.1 Skill级 Runtime Config 生效情况

1.  `relationship`：当前主要流程在代码中固定执行，Skill级 runtime\_config 可维护但参与度有限。
2.  `code`：部分由 Step Runtime 决定（见下节）。
3.  `asset`：除 Step Runtime 外，Skill Runtime 中 `kb_*` 相关参数会参与知识文档检索。
4.  `lineage`：主要由 Step Runtime 参数控制路径规模。
5.  `synonym`：主要由 Step Runtime 参数控制聚类规模。
6.  `general`：主要由 Step Runtime 参数控制汇总条数。

### 5.2 Step Runtime Config 已明确生效的典型参数

1.  `code.table_scope_infer.max_selected_tables`
2.  `asset.table_scope_infer.max_selected_tables`
3.  `asset.knowledge_retrieve.kb_top_k / kb_max_chars`（与 Skill Runtime 合并）
4.  `lineage.table_scope_infer.max_selected_tables`
5.  `lineage.lineage_path_infer.max_paths / max_hops`
6.  `synonym.table_scope_infer.max_selected_tables`
7.  `synonym.synonym_cluster_build.max_clusters`
8.  `general.table_scope_infer.max_selected_tables`
9.  `general.mixed_summarize.max_highlights`

### 5.3 绑定配置的生效前提

Skill 绑定要真实生效，需同时满足：

1.  绑定状态为 `ACTIVE`
2.  绑定执行引擎存在且 `enabled=true`
3.  执行引擎连接与鉴权可用

否则会降级为 `local` 流程。

## 6\. 推荐维护流程（生产可用）

### 6.1 调整执行引擎（Provider）推荐顺序

1.  进入 `执行引擎配置`，先编辑执行引擎参数并保存。
2.  点击 `测试`，确认连通/鉴权/耗时。
3.  若测试通过，再进入 Skill 的 `绑定` 页面切换执行引擎。
4.  `保存` 绑定后先小流量验证，再 `发布`。
5.  观察 `日志` 中调用状态、HTTP 状态、耗时、token、错误信息。

### 6.2 调整 Skill 逻辑推荐顺序

1.  先在 `详情` 查看当前配置基线。
2.  在 `编辑` 修改 Skill Runtime/Contract（必要时）。
3.  在 `步骤` 修改对应 Step Runtime 参数。
4.  发起一次真实问数任务验证结果。
5.  如效果异常，优先回滚绑定版本或恢复 Step 参数。

## 7\. 常见问题与排查

### 7.1 “我改了参数但结果没变化”

按顺序检查：

1.  改的是不是“当前版本真实读取”的参数（见第5节）？
2.  是否保存成功（页面提示）？
3.  该任务是否命中了你改的 Skill？
4.  该任务是否走了绑定执行引擎，还是已降级到 local？
5.  查看 `Skill Run` 详情与 `执行引擎调用日志` 验证执行路径。

### 7.2 “执行引擎测试成功，但正式任务没走这个执行引擎”

常见原因：

1.  Skill 绑定状态不是 `ACTIVE`
2.  执行引擎 `enabled=false`
3.  Skill 绑定到了其他执行引擎
4.  正式调用异常触发自动降级到 local（看调用日志可确认）

### 7.3 “为什么 runtime\_config 里看不到 model/temperature”

这是设计行为：  
`model` 与 `temperature` 已限制为 `.env` 维护，页面 runtime\_config 会自动忽略这两项。

## 8\. 与 Agent资产配置（上半区）的关系

虽然本手册重点是“执行引擎（Provider）与技能（Skill）”，但需注意：

1.  上半区 Agent 资产用于维护系统级 Prompt、输入/输出 Schema、运行时参数等。
2.  这些配置会影响对应 AI 场景的调用内容。
3.  其中 `model/temperature` 同样遵循 `.env` 管控策略，不在页面开放为最终生效源。

## 9\. 关键数据表（便于运维/排查）

1.  `ai_agent_providers`：执行引擎配置
2.  `ai_ask_skill_provider_bindings`：Skill 与执行引擎绑定
3.  `ai_provider_invocation_logs`：执行引擎调用日志
4.  `ai_config_releases`：发布/回滚记录
5.  `ai_ask_skills`：Skill 主配置
6.  `ai_ask_skill_steps`：Skill 步骤配置
7.  `ai_ask_skill_runs` / `ai_ask_skill_run_steps`：任务执行轨迹

## 10\. 维护边界与注意事项

1.  不建议直接改数据库绕过页面，除非紧急故障处理。
2.  发布前先测试，发布后看日志，再扩大使用范围。
3.  大改配置请保留变更记录（谁改的、改了什么、为什么、回滚点）。
4.  关系类 Skill 当前部分步骤参数仍是“半编排”状态，后续如需完全流程引擎化需再做专项改造。

## 11\. 相关文档

1.  Dify 接入按 Skill 分流：`docs/03_AI与问数/Dify接入按Skill分流配置操作手册.md`
