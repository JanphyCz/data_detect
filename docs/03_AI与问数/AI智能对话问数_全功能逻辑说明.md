# AI智能对话问数全功能逻辑说明（大纲+明细）

> 适用范围：当前仓库实现（`app/main.py`、`app/handlers/ai_ask_handlers.py`、`app/models.py`）
> 
> 更新时间：2026-05-06
> 
> 目标：将“AI智能对话问数”从接口、执行引擎、Skill流水线、状态机、Artifact、配置与排障进行一体化说明，支持产品、研发、运维、审计统一理解。

* * *

## 1\. 系统总览（大纲）

AI智能对话问数是一个“会话驱动 + 任务异步执行 + Skill流水线 + Agent Runtime + 可回溯证据”的分析系统，核心能力包括：

1.  会话管理：支持多会话、历史消息、任务和结果回看。
2.  问题路由：按 `analysis_type` / `skill_code` 进入不同分析技能。
3.  双执行路径：
    -   本地内置引擎（`local`）
    -   外部Provider（当前支持 `dify`）
4.  双交互模式：
    -   非流式 `POST /messages`（提交即返回task，后台执行）
    -   流式 `POST /messages/stream`（SSE持续推送 `start/progress/delta/done/error`，并可带 `plan_update/retrieval_update/compression_*` 阶段）
5.  CodeX式连续任务执行：支持 `track_mode=same_task`，在多轮中复用同一运行中任务，持续推进计划步骤。
6.  模型窗口自适应上下文：按模型最大上下文窗口进行估算与自动压缩，不依赖前端固定输入上限。
7.  检索优先：先做证据检索打包（top-k + token budget），再进入LLM总结，减少全量上下文注入。
8.  结构化落库：任务、计划、记忆块、检索命中、结果、证据、图谱快照、步骤日志、Artifact均可追溯。
9.  可配置运行时：Skill/Step/Agent Prompt/Provider/Binding均可在后台配置。

* * *

## 2\. 架构与核心组件（明细）

### 2.1 分层

1.  接口层（Flask Route）：`app/main.py` 下 `/api/v1/ai-ask/*`
2.  业务编排层：`AiAskHandler`（`app/handlers/ai_ask_handlers.py`）
3.  数据模型层：`app/models.py` 中 `AiAsk*`、`AiAgent*`、`AiProvider*` 等表
4.  外部AI调用层：
    -   OpenAI兼容调用：`_call_openai_chat` / `_call_openai_chat_stream`
    -   Dify调用：`_invoke_dify_provider`

### 2.2 主执行对象

1.  会话：`AiAskSession`
2.  消息：`AiAskMessage`
3.  任务：`AiAskTask`
4.  Skill运行：`AiAskSkillRun`
5.  Skill步骤：`AiAskSkillRunStep`
6.  结果：`AiAskResult`
7.  证据：`AiAskResultEvidence`
8.  图谱快照：`AiAskGraphSnapshot`
9.  产物：`AiAskSkillArtifact`

* * *

## 3\. API能力全景（按模块）

以下为当前AI问数核心接口族（均在 `/api/v1/ai-ask` 下）。

### 3.1 会话与消息

1.  `GET /sessions`：会话列表（分页）
2.  `POST /sessions`：创建会话
3.  `GET /sessions/{session_id}`：会话详情（含messages/tasks/results）
4.  `PUT /sessions/{session_id}`：重命名会话
5.  `DELETE /sessions/{session_id}`：删除会话及关联数据
6.  `POST /sessions/{session_id}/messages`：发送消息（非流式）
7.  `POST /sessions/{session_id}/messages/stream`：发送消息（SSE流式）
8.  `POST /sessions/{session_id}/attachments`：会话附件绑定（轻量接口）

### 3.2 任务与结果

1.  `GET /sessions/{session_id}/tasks`：会话任务列表
2.  `GET /sessions/{session_id}/results`：会话结果列表（含证据和图）
3.  `GET /tasks/{task_id}`：任务详情
4.  `POST /tasks/{task_id}/retry`：任务重试

### 3.3 Skill运行与重跑

1.  `GET /skill-runs/{run_ref}`：run详情（含steps/artifacts）
2.  `POST /skill-runs/{run_ref}/rerun`：按 `full/from_failed` 重跑

### 3.4 Prompt / Skill / Provider / Binding 配置面

1.  模板
    -   `GET /templates`
    -   `GET /templates/{template_ref}`
    -   `PUT /templates/{template_ref}`
2.  Skill
    -   `GET /skills`
    -   `GET /skills/{skill_ref}`
    -   `PUT /skills/{skill_ref}`
    -   `GET /skills/{skill_ref}/steps`
    -   `PUT /skills/{skill_ref}/steps/{step_code}`
3.  Agent Prompt
    -   `GET /agent-prompts/inventory`
    -   `GET /agent-prompts`
    -   `GET /agent-prompts/{asset_ref}`
    -   `PUT /agent-prompts/{asset_ref}`
    -   `POST /agent-prompts/{asset_ref}/test`
    -   `POST /agent-prompts/{asset_ref}/publish`
    -   以及发布/测试/调用日志列表接口
4.  Provider与Binding
    -   `GET /providers`
    -   `PUT /providers/{provider_ref}`
    -   `POST /providers/{provider_ref}/test`
    -   `GET /skill-bindings`
    -   `PUT /skill-bindings/{skill_ref}`
    -   `POST /skill-bindings/{skill_ref}/publish`
    -   `GET /provider-invocations`
    -   `GET /config-releases`

### 3.5 历史与图谱

1.  `GET /history/overview`
2.  `GET /graphs/overview`
3.  `GET /graphs/view`
4.  `GET /graphs/node-detail`
5.  `GET /graphs/path`

* * *

## 4\. 数据模型与字段语义（核心表）

### 4.1 会话链路

1.  `ai_ask_sessions`：会话主表
    -   `source_id`：会话默认数据源
    -   `status`：ACTIVE等
2.  `ai_ask_messages`：消息表
    -   `role`：USER / ASSISTANT
    -   `content_text`：展示文本
    -   `content_json`：结构化内容
3.  `ai_ask_attachments`：消息附件表

### 4.2 执行链路

1.  `ai_ask_tasks`
    -   `status`：`PENDING/RUNNING/SUCCESS/FAILED`
    -   `task_mode`：`CHAT/AGENT`（当前任务执行形态）
    -   `analysis_type`：relation/lineage/code/synonym/asset/general
    -   `skill_code`：relationship/lineage/code/synonym/asset/general
    -   `skill_run_id`：最终绑定run
    -   `plan_json`：任务级计划快照
    -   `memory_state_json`：任务级记忆状态快照
    -   `active_plan_step`：当前激活的计划步骤
2.  `ai_ask_skill_runs`
    -   一次Skill执行主记录
3.  `ai_ask_skill_run_steps`
    -   具体步骤日志（输入/输出/sql\_text/row\_count/duration/error）
    -   `status`：当前已对齐三态 `SUCCESS/DEGRADED/FAILED`
4.  `ai_ask_agent_plan_steps`
    -   Agent计划步骤明细（`step_code/step_name/step_no/status/goal/output/error`）
    -   支持同一步骤多次更新（upsert）与Task计划同步
5.  `ai_ask_agent_memory_blocks`
    -   Agent记忆块（`raw/summary/episodic/working`）
    -   记录来源、摘要、tokens估算、生命周期状态
6.  `ai_ask_agent_retrieval_hits`
    -   检索命中明细（来源类型、来源引用、分值、片段、turn\_no）
    -   作为“检索优先”策略的审计证据

### 4.3 结果链路

1.  `ai_ask_results`
    -   `summary_text` + `detail_markdown` + `structured_json`
    -   `model_name`、`tokens_input/output`
2.  `ai_ask_result_evidences`
    -   证据明细（top\_table、code\_dictionary、asset\_class等）
3.  `ai_ask_graph_snapshots`
    -   图谱快照（nodes/edges）
4.  `ai_ask_skill_artifacts`
    -   产物注册信息（路径、类型、大小、meta）

### 4.4 迁移与兼容

1.  `ensure_schema` 会自动创建新增Agent表：
    -   `ai_ask_agent_memory_blocks`
    -   `ai_ask_agent_plan_steps`
    -   `ai_ask_agent_retrieval_hits`
2.  `_ensure_ai_ask_runtime_columns` 会自动补齐 `ai_ask_tasks` 新字段：
    -   `task_mode`
    -   `plan_json`
    -   `memory_state_json`
    -   `active_plan_step`
3.  旧任务数据不受影响；新字段为空时会在运行时按默认值初始化。

* * *

## 5\. 请求到结果的完整生命周期

### 5.1 非流式 `send_message`

1.  校验会话与请求体（内容非空、数据源合法）。
2.  解析 `source_id`、附件、`analysis_type`、`skill_code`。
3.  写入 `USER` 消息。
4.  构建上下文：
    -   按模型窗口配置估算token预算
    -   优先保留近期消息
    -   触发阈值后自动压缩旧消息为摘要块
5.  若 `track_mode=same_task` 且会话中有运行中任务，则复用该任务并更新输入上下文。
6.  否则新建 `AiAskTask(status=PENDING, task_mode=AGENT)`。
7.  初始化任务运行态（plan/memory/active\_step）。
8.  异步触发 `execute_task_async(task_id)`。
9.  接口立即返回 `session/message/task`（复用场景附带 `task_reused=true`）。

### 5.2 流式 `stream_message`

1.  与非流式同样先落 `USER消息 + Task`（支持 `track_mode=same_task`）。
2.  开工作线程执行 `execute_task_async`，并注册delta/progress回调。
3.  通过SSE队列返回事件：
    -   `start`：含 `session_id/message_id/task_id/analysis_type/skill_code`
    -   `progress`：含 `stage` 与阶段参数（step/compression/plan/retrieval/llm）
    -   `delta`：模型增量文本
    -   `done`：任务最终状态、`result_id`、`summary`、`context_meta`、`retrieval_meta`
    -   `error`：流式过程异常
4.  SSE响应头包含 `text/event-stream` 与 `X-Accel-Buffering: no`。

### 5.3 Task最终状态

1.  `PENDING -> RUNNING`
2.  成功：`RUNNING -> SUCCESS`，绑定 `output_result_id`
3.  失败：`RUNNING -> FAILED`，写 `error_message`

说明：

1.  Task状态是“整条任务是否产出可用结果”的状态，不等价于每个步骤都100%理想。
2.  Skill六分类仍保留不变：`relationship/code/asset/lineage/synonym/general`。
3.  在AGENT模式下，Task还会持续同步计划状态与当前活跃步骤。

* * *

## 6\. 路由与Skill选择逻辑

### 6.1 analysis\_type判定

1.  若请求显式传 `analysis_type` 且非auto，则按显式值。
2.  否则由 `_guess_analysis_type(content)` 推断。

### 6.2 skill\_code判定

1.  若显式传 `skill_code` 且非auto，优先使用。
2.  否则由 `analysis_type -> skill_code` 映射。
3.  最终落到六大skill之一：
    -   relationship
    -   code
    -   asset
    -   lineage
    -   synonym
    -   general

### 6.3 Provider绑定判定

1.  查 `AiAskSkillProviderBinding(skill_code)`。
2.  若绑定ACTIVE且provider可用，先走provider（如dify）。
3.  provider异常时自动降级到本地local流水线，不直接让task失败。

* * *

## 7\. Skill执行引擎总流程

`execute_task_async(task_id)` 核心逻辑：

1.  任务置RUNNING并记录开始时间。
2.  解析输入载荷：`message/source/analysis_type/skill_code/attachments/context`。
3.  尝试provider路径（若绑定非local且可用）。
4.  provider成功：直接 `_finalize_provider_result` 产出结果并结束。
5.  provider失败：记录provider调用失败日志，降级local。
6.  local按skill\_code进入对应pipeline。
7.  pipeline内部：逐步 `log step -> finish step`。
8.  构造result/evidence/graph/message并回填task/run。
9.  提交事务。

* * *

## 8\. 六大Skill功能逻辑（详细）

## 8.1 relationship（表间关系分析）

步骤顺序：

1.  `table_scope_infer`（RULE）
2.  `pk_fk_extract`（SQL语义步骤，实际ORM）
3.  `enum_overlap_sql`（SQL语义步骤，实际ORM+集合计算）
4.  `relation_fusion`（RULE）
5.  `result_render`（RENDER）

### Step-1 table\_scope\_infer

1.  输入：`ask_text/source_id`
2.  过程：关键词/表名匹配 + 可选AI辅助范围识别
3.  输出：`selected_table_names`、计数

### Step-2 pk\_fk\_extract

1.  输入：Step1选表
2.  数据来源：`_build_context_dataset` 中 `code_fields`
3.  判定逻辑：匹配 `LOGICAL_FOREIGN_KEY_FIELD / PHYSICAL_PRIMARY_KEY_FIELD / LOGICAL_PRIMARY_KEY_FIELD` 及关键字线索
4.  输出：`pk_fk_candidates`

### Step-3 enum\_overlap\_sql（重点）

1.  输入：pk/fk候选字段
2.  实际执行方式：
    -   查询 `CodeFieldProbeResult`、`CodeFieldEnumValue`、`DataSourceFieldDistinctValue`
    -   在Python中做集合运算，不是拼接原生SQL直接执行
3.  指标计算：
    -   `intersection_count`
    -   `fk_in_pk_ratio`
    -   `pk_in_fk_ratio`
    -   `jaccard`
    -   `orphan_ratio`
4.  关系判定：
    -   `FK_SUBSET_OF_PK / SET_EQUAL / STRONG_OVERLAP / PARTIAL_OVERLAP / DISJOINT`
5.  场景标签增强（包含关系扩展规则）：
    -   `PARENT_CHILD_1_TO_N`
    -   `FULLSET_SUBSET_1_TO_1`
    -   `FULL_INC_COMPLEMENT`
    -   `WIDE_ATOMIC_COVERAGE`
6.  可审计性：`sql_text` 写入审计摘要（Q1~Q5、公式、表范围、指标数量）。
7.  状态规则：
    -   正常有指标：SUCCESS
    -   无overlap指标：写DEGRADED（附degraded\_reason/error\_message）

### Step-4 relation\_fusion

1.  将基础图边与overlap指标融合。
2.  计算边 `confidence` 与 `confidence_level`（LOW/MEDIUM/HIGH）。
3.  输出 `top_relation_edges`、`relationship_overlap_metrics`。

### Step-5 result\_render

1.  先尝试LLM摘要。
2.  若LLM失败/空输出/偏题，回退规则摘要（rule+stats-engine）。
3.  落库：
    -   `AiAskResult`
    -   `AiAskResultEvidence`
    -   `AiAskGraphSnapshot`
    -   `ASSISTANT`消息
4.  产物（Artifact）落地并登记：
    -   `overlap_metrics_json`
    -   `overlap_metrics_table_json`（table\_id粒度）
    -   `top_edges_csv`
    -   `graph_snapshot_json`
5.  步骤状态按LLM状态映射三态（见第10章）。

## 8.2 code（代码字段体系）

步骤：

1.  `table_scope_infer`
2.  `code_field_collect`
3.  `distinct_sample_bind`
4.  `standard_mapping`
5.  `code_risk_rank`
6.  `result_render`

关键输出：

1.  `dictionary_rows`：代码字段字典建议
2.  `import_rows`：可导入标准代码映射候选
3.  `sample_bindings`：字段样本绑定（distinct样本）
4.  `risk_rows/high_risk_rows`：映射风险分级结果
5.  result evidences：`code_dictionary`

## 8.3 asset（资产分类）

步骤：

1.  `table_scope_infer`
2.  `taxonomy_prepare`
3.  `knowledge_retrieve`
4.  `asset_classify`
5.  `asset_class_rank`
6.  `result_render`

关键点：

1.  先做 L1-L5 知识检索，再做资产分类。
2.  结合敏感分、代码字段密度、表级类型等规则分桶。
3.  输出 `asset_classification`、`knowledge_hits`、`ranked_asset_classes`。
4.  result evidences：`asset_class`

## 8.4 lineage（血缘）

步骤：

1.  `table_scope_infer`
2.  `lineage_focus_bind`
3.  `lineage_path_infer`
4.  `lineage_path_rank`
5.  `result_render`

关键输出：

1.  焦点表绑定
2.  上下游路径推断
3.  路径排序结果与图谱快照

## 8.5 synonym（同义字段）

步骤：

1.  `table_scope_infer`
2.  `synonym_cluster_build`
3.  `synonym_cluster_rank`
4.  `result_render`

关键输出：

1.  跨表同义字段聚类
2.  聚类排序结果
3.  聚类证据与建议

## 8.6 general（综合分析）

步骤：

1.  `table_scope_infer`
2.  `mixed_summarize`
3.  `general_highlight_rank`
4.  `result_render`

关键输出：

1.  覆盖规模、高敏感、高数据量、代码字段密度等综合highlight
2.  先排序再输出高优先级高亮
3.  `next_actions` 建议

* * *

## 9\. context dataset与证据构建机制

`_build_context_dataset` 是多数Skill的证据底座，主要聚合：

1.  `tables`：表级元信息
2.  `fields`：字段元信息
3.  `quality`：质量指标
4.  `sensitive`：敏感探测结果
5.  `code_fields`：代码字段探查结果
6.  `table_level`：表级AI探查结果
7.  可选 `field_distinct_samples`：distinct样本（由runtime控制）

注意：数据量大时会有截断上限（如列表取前N）以避免payload失控。

* * *

## 10\. 状态机与展示语义（重点）

### 10.1 三层状态

1.  Task状态：`PENDING/RUNNING/SUCCESS/FAILED`
2.  Step状态：`SUCCESS/DEGRADED/FAILED`
3.  LLM状态：`SUCCESS/DEGRADED/SKIPPED/FAILED`（内部语义）

### 10.2 Step与LLM对齐规则

`_step_status_from_llm_status`：

1.  `SUCCESS -> SUCCESS`
2.  `DEGRADED/SKIPPED -> DEGRADED`
3.  其它（如FAILED） -> `FAILED`

### 10.3 为什么“任务成功但步骤可能DEGRADED”

因为系统允许“可用降级”：

1.  LLM失败但规则结果可生成 -> 仍产出结果
2.  provider失败但local成功 -> 仍成功
3.  某一步证据不足但整体可回答 -> 任务成功

这不是误报，而是“可用优先 + 可审计降级”的设计。

* * *

## 11\. enum\_overlap\_sql审计与规则增强落地点

当前实现已经具备以下能力：

1.  包含关系/重叠关系指标计算
2.  场景标签（PARENT\_CHILD\_1\_TO\_N 等）
3.  `sql_text` 审计摘要写入（明确查询来源、公式、关系判定）
4.  table\_id颗粒度产物输出（见第12章）

仍需注意：

1.  该步骤名带`sql`，但当前主体是ORM查询+集合计算。
2.  如需“真正SQL可重放”，可在后续增加：
    -   参数化SQL模板存档
    -   关键中间表快照ID
    -   SQL执行计划摘要

* * *

## 12\. Artifact机制（后端存储）

### 12.1 产物生成位置

relationship的 `result_render` 阶段。

### 12.2 产物类型

1.  `overlap_metrics_json`
    -   全量/半全量关系指标（table\_pair粒度）
2.  `overlap_metrics_table_json`
    -   按 `table_id` 分片的指标集（table\_id粒度）
3.  `top_edges_csv`
    -   关系边TopN，便于审阅与导出
4.  `graph_snapshot_json`
    -   图谱结构快照

### 12.3 落库与文件落地

1.  文件写入目录：`UPLOAD_FOLDER/ai_ask_artifacts/{run_id}/...`
2.  DB登记：`ai_ask_skill_artifacts`
    -   `artifact_type/file_path/file_name/file_size_bytes/meta_json`

### 12.4 table\_id颗粒度保证

通过 `overlap_metrics_table_json` 对每个table\_id建分片文件并单独登记，满足table\_id级追溯。

* * *

## 13\. Provider路径与降级策略

### 13.1 Dify调用

1.  依据Skill Binding获取provider与映射模板。
2.  请求参数：`query + inputs + response_mode + user`。
3.  超时/重试：优先provider配置，回退到系统默认。
4.  响应映射：`summary/markdown/model/llm_status/error/tokens`。

### 13.2 失败降级

1.  若provider调用失败：run记FAILED（provider侧），写调用日志。
2.  主任务不立刻失败，自动转local pipeline执行。

* * *

## 14\. 流式输出机制与前端联动要点

### 14.1 后端机制

1.  `stream_message` + 工作线程执行
2.  执行中通过 `_emit_stream_delta` 回推token片段
3.  SSE主事件：`start/progress/delta/done/error`
4.  `progress.stage` 关键阶段包括：
    -   `step_finished`
    -   `compression_start`
    -   `compression_done`
    -   `plan_update`
    -   `retrieval_update`
    -   `llm_prepare/llm_request/llm_first_token/llm_error/llm_done`
5.  兼容直推事件：`compression_start/compression_done/plan_update/retrieval_update`（部分链路直接以event名下发）

### 14.2 前端消费要求（实现原则）

1.  `delta` 只能用于增量拼接，不做最终排版定稿。
2.  `done` 后应进行一次“最终Markdown重渲染”。
3.  表格/代码块/换行建议在`done`后统一规范化，避免流式阶段半结构文本导致错排。
4.  建议在前端任务时间线中分别展示：步骤更新、上下文压缩、计划更新、检索更新。
5.  `compression_start/compression_done` 主要用于可观测性；未触发不代表异常，仅表示当前轮上下文未超阈值。

* * *

## 15\. 配置体系与生效口径（重点）

### 15.1 环境配置（config.py）

1.  AI问数通用：
    -   `AI_ASK_RESPONSE_FORMAT`
    -   `AI_ASK_INPUT_MAX_CHARS`
    -   `AI_ASK_SUMMARY_MAX_CHARS`
    -   `AI_ASK_MARKDOWN_MAX_CHARS`
    -   `AI_ASK_CONTEXT_MAX_MESSAGES`
    -   `AI_ASK_CONTEXT_MAX_CHARS`
2.  Dify：
    -   `DIFY_BASE_URL`
    -   `DIFY_API_KEY`

说明：

1.  当前前端发送端已取消“12000字符”硬限制，`textarea` 也不再用于限制问句长度。
2.  `AI_ASK_INPUT_MAX_CHARS` 在构造参数中仍保留，但发送链路已不作为核心拦截条件。
3.  上下文主控逻辑已转为“模型窗口自适应压缩”，`AI_ASK_CONTEXT_MAX_MESSAGES/CHARS` 仅作为兼容参数，不是唯一约束。

### 15.2 运行时配置层级

1.  Agent Prompt Asset `runtime_config`
2.  Skill `runtime_config`
3.  Skill Step `runtime_config + timeout_sec/retry_count`
4.  Provider `timeout_sec/retry_count`
5.  Binding `request_template/response_mapping`

### 15.3 timeout参数“显示值 vs 真生效”

当前真实生效以“调用点读取值”为准：

1.  LLM主调用：优先 `runtime_asset.timeout_sec`，否则 `self._ai_timeout_sec`
2.  表范围AI识别：`question_table_scope_timeout_sec`
3.  Dify调用：`provider.timeout_sec`（无效时回退系统默认）
4.  Step表中的 `timeout_sec` 当前主要用于配置展示/一致性管理，不是每个步骤都直接拿它做中断控制。

结论：timeout虽多，但并非每个都形成硬执行中断。要看具体函数是否读取该值。

### 15.4 模型窗口自适应上下文参数（runtime\_config）

`ai_ask_chat_analyst` 的 `runtime_config` 支持以下关键参数：

1.  `model_max_context_tokens`：模型上下文窗口上限（默认按256k口径）。
2.  `context_reserve_output_tokens`：为输出预留token。
3.  `context_safety_margin_tokens`：安全余量，降低溢出风险。
4.  `context_compress_trigger_ratio`：触发压缩阈值比例。
5.  `context_compress_target_ratio`：压缩后目标比例。
6.  `context_recent_keep_messages`：压缩时保留最近消息条数。
7.  `context_fetch_messages`：构建上下文时回看消息上限。
8.  `retrieval_budget_tokens`：检索证据块打包预算。

* * *

## 16\. 当前已知边界与易误解点

1.  `enum_overlap_sql` 名称会让人误解为“纯SQL执行”，实际是ORM+集合计算。
2.  Step为SUCCESS并不代表“业务结论绝对正确”，代表“该步骤按当前策略完成”。
3.  Task SUCCESS允许包含DEGRADED路径（容错设计）。
4.  504网关超时常见于网关层/反向代理层，不一定是应用内部timeout。
5.  Provider与local双路径并存时，需结合 run日志判断实际走哪条路径。
6.  `compression_start/compression_done` 只在“触发了压缩”时出现，不是每轮必有事件。
7.  `track_mode=same_task` 需要会话内存在 `PENDING/RUNNING` 任务才会复用，否则自动新建任务。
8.  AGENT模式是运行时编排增强，不改变既有skill分类和业务语义。

* * *

## 17\. 排障手册（按现象）

### 17.1 现象：对话卡住或长时间“AI正在生成”

排查顺序：

1.  检查前端是否正确处理SSE `delta/done/error`。
2.  检查后端是否有 `execute_task_async` 异常日志。
3.  查看 `AiAskTask.status` 是否从RUNNING转移。
4.  若固定约300秒失败并报504，重点查Nginx/Gateway超时配置。

### 17.2 现象：步骤都SUCCESS但结果质量差

1.  检查 `AiAskSkillRunStep.output/sql_text/error_message` 细节。
2.  检查 `structured_json.llm.status/error` 是否DEGRADED。
3.  确认是否触发了fallback（`query_focus_applied.used_fallback`）。

### 17.3 现象：任务详情一直“暂无Artifact”

1.  当前Artifact主要在relationship落地。
2.  非relationship任务通常不会产出上述4类artifact。
3.  需检查run是否执行到relationship `result_render` 并成功提交。

* * *

## 18\. 审计与运营建议

1.  在任务详情页增加“执行路径”字段：`provider(local/dify)`。
2.  将Step状态、LLM状态、Fallback原因并排显示。
3.  在enum\_overlap\_sql详情中展示：
    -   审计摘要（已有）
    -   指标样本TopN
    -   规则命中统计
4.  提供Artifact下载与按table\_id筛选入口（前端可选）。

* * *

## 19\. 面向二开的扩展点

1.  新增Skill：在 `_seed_skills`、`_seed_skill_steps`、`execute_task_async` 增加分支。
2.  新增Provider：扩展 `_norm_provider_code` 与 `_invoke_*_provider`。
3.  新增Artifact：在对应pipeline `result_render`阶段落地并登记。
4.  新增图能力：扩展 `graphs_*` 系列接口的过滤维度。

* * *

## 20\. 附录：relationship五步骤输入输出总表

1.  table\_scope\_infer
    -   入参：ask\_text/source\_id
    -   出参：selected\_table\_names
2.  pk\_fk\_extract
    -   入参：selected\_tables + code\_fields
    -   出参：pk\_fk\_candidates
3.  enum\_overlap\_sql
    -   入参：pk\_fk\_candidates + distinct values
    -   出参：enum\_overlap\_evidences + enum\_overlap\_metrics + sql\_text审计摘要
4.  relation\_fusion
    -   入参：graph edges + overlap metrics
    -   出参：enhanced edges + confidence + top\_relation\_edges
5.  result\_render
    -   入参：融合结果 + dataset + context
    -   出参：AiAskResult + Evidence + Graph + AssistantMessage + Artifacts

* * *

## 21\. 附录：关键词与对象映射

1.  analysis\_type
    -   `relation/lineage/code/synonym/asset/general`
2.  skill\_code
    -   `relationship/lineage/code/synonym/asset/general`
3.  主要ID前缀
    -   Session: `AQS`
    -   Message: `AQM`
    -   Task: `AQT`
    -   Result: `AQR`
    -   Graph: `AQG`
    -   Skill: `ASK`
    -   SkillStep: `ASTP`
    -   SkillRun: `ASR`
    -   Artifact: `ASA`

* * *

## 22\. 结论

当前AI智能对话问数已升级为“Skill流水线 + Agent Runtime”并行能力框架，已具备以下落地特征：

1.  保留六大skill分类语义（`relationship/code/asset/lineage/synonym/general`）。
2.  支持 `track_mode=same_task` 的连续多轮任务推进。
3.  支持模型窗口驱动的上下文预算与自动压缩（接近阈值时触发压缩）。
4.  支持检索优先证据打包，并记录检索命中明细用于审计。
5.  支持计划步骤与记忆块落库，前后端可观测性增强（时间线/Agent视图）。

这意味着系统已可以按“CodeX式复杂任务处理”方式运行，而不是每轮注入全量上下文。
