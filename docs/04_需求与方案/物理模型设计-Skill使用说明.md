# 物理模型设计 Skill 使用说明

> **HTML 版（推荐阅读）**：[物理模型设计-Skill使用说明.html](./物理模型设计-Skill使用说明.html) — 含侧边目录、流程图与打印样式。

本文档说明如何在 **DataDetection** 项目中，配合个人级 Cursor Skill **`physical-model-design`**，完成「逻辑模型 → 物理表/字段映射 → 规则固化 → PostgreSQL DDL/清洗 SQL」的完整落地流程。

> **定位**：Skill 面向**任意业务域**的方法论；本仓库当前绑定的是 **lifecycle-fgw**（发改「项目全生命周期」）**参考样例**，用于验证流程可行，并非 Skill 只能用于该域。

---

## 1. 三层结构（先读这一节）

| 层次 | 位置 | 职责 |
|------|------|------|
| **Skill（通用）** | `~/.cursor/skills/physical-model-design/` | 阶段划分、人机分工、质量门禁、Agent 复核 SOP、反模式；**不含**具体表名 |
| **领域包（按业务替换）** | 项目内 `config/domain-profile.*.yaml` | 逻辑 Excel 路径、产物命名、目标 schema、JOIN 键、噪声表、门禁阈值 |
| **参考实现（本仓库）** | `output/physical_mapping/` | 可执行的 Python 流水线、YAML 规则、中间 JSON、SQL 生成器 |

新域接入时：**复制流水线目录结构 + 新建 domain-profile + 替换 ontology**，不必修改 Skill 主文件。

```mermaid
flowchart TB
  subgraph config [配置层]
    skillCfg[.cursor/skill-config.yaml]
    domainProfile[config/domain-profile.yaml]
    yamlRules[physical_mapping/config/*.yaml]
  end
  subgraph auto [规则流水线]
    runMap[run_mapping.py]
    excelOut[映射Excel与质量摘要]
    bundle[Agent复核包.md]
  end
  subgraph agent [Cursor_Agent]
    review[复核报告-Agent.md]
    fixes[字段纠正CSV与主表裁定JSON]
  end
  subgraph land [落地]
    patch[改table_rules后重跑]
    genSql[generate_sql.py]
    pg[DDL与cleanse SQL]
  end
  skillCfg --> domainProfile
  domainProfile --> runMap
  yamlRules --> runMap
  runMap --> excelOut
  runMap --> bundle
  bundle --> review
  review --> fixes
  fixes --> patch
  patch --> runMap
  excelOut --> genSql
  genSql --> pg
```

---

## 2. Skill 安装与触发

### 2.1 安装位置

个人 Skill（跨项目可用）：

```text
C:\Users\Administrator\.cursor\skills\physical-model-design\
├── SKILL.md                    # 主流程（Phase 0–5）
├── reference.md                # 探查证据接口、产物类型
├── agent-review-playbook.md    # Agent 复核手册
├── rule-tuning-guide.md        # YAML 回写指南
├── quality-gates.md            # 质量门禁
├── new-domain-checklist.md     # 新业务域 10 步清单
├── templates/                  # domain-profile、报告、CSV 模板
└── examples/lifecycle-fgw/     # 生命周期样例说明（非默认域）
```

**不要**在 `~/.cursor/skills-cursor/` 下自建 Skill（系统内置目录）。

### 2.2 在 Cursor 中如何使用

1. 打开本仓库，确保 [`.cursor/skill-config.yaml`](../../.cursor/skill-config.yaml) 存在且 `project_root` 正确。
2. 在对话中说明任务，例如：
   - 「按 physical-model-design Skill，对当前映射做 Agent 深度复核」
   - 「逻辑模型映射、主表裁定、生成 PG 清洗 SQL」
3. 使用 `@` 引用关键文件（见 §6），Agent 会按 Skill 的 Phase 顺序执行。

Skill 的 `description` 已包含触发词：物理模型设计、逻辑落物理、主表裁定、DDL、清洗 SQL 等。

### 2.3 人机分工（必须遵守）

| 环节 | 承担方 | 说明 |
|------|--------|------|
| 表/字段候选、评分、Excel/JSON 导出 | **规则流水线** | 可重复、可审计；约 5–10 分钟/全库 |
| 主表争议、噪声表、PK 占位、业务语义 | **Cursor Agent** | 读复核包 + 映射 Excel；**默认不用** `.env` 里 `TABLE_TYPE_AI_*` |
| 规则固化 | **人确认 + YAML** | 主要改 `table_rules.yaml`、`scoring_weights.yaml` |
| 无人值守 LLM 批量纠正 | **可选** | `run_mapping.py --use-external-llm`；非推荐路径 |

---

## 3. 本仓库配置说明

### 3.1 项目级：`/.cursor/skill-config.yaml`

```yaml
project_root: "D:/Thinvent/02_DataDetection_V/02_DataDetection"
model_pack: "lifecycle-fgw"
pipeline_dir: "{project_root}/output/physical_mapping"
domain_profile: "{project_root}/config/domain-profile.lifecycle-fgw.yaml"
```

| 键 | 含义 |
|----|------|
| `project_root` | 仓库根目录（换机器需改） |
| `model_pack` | 当前领域包标识，与 `domain-profile.*.yaml` 对应 |
| `pipeline_dir` | 规则流水线目录 |
| `domain_profile` | 领域包配置文件路径 |

### 3.2 领域包：`/config/domain-profile.lifecycle-fgw.yaml`

定义**本样例域**的输入输出路径与 SQL 参数（新域应复制 Skill 内 `templates/domain-profile.example.yaml` 另建文件）。

| 配置块 | 关键项 | lifecycle-fgw 示例 |
|--------|--------|---------------------|
| 逻辑输入 | `logic_excel`, `logic_sheet` | `output/项目全生命周期-逻辑模型表结构.xlsx`，Sheet「逻辑模型表结构」 |
| 映射产出 | `mapping_excel`, `quality_summary`, `issues_csv` | `output/项目全生命周期-物理模型映射.xlsx` 等 |
| Agent | `agent_bundle`, `agent_report`, `field_corrections_csv` | `output/物理模型映射-Agent复核包.md` 等 |
| 规则文件 | `ontology_file`, `table_rules_file` … | 均在 `output/physical_mapping/config/` |
| PG 落地 | `target_schema`, `source_schema`, `join_keys` | `dm_lifecycle`、`public`、`project_code` 等 |
| 门禁 | `quality_gates` | 主表集中度 ≥80%、高置信 ≥50%（目标值） |

### 3.3 流水线配置：`output/physical_mapping/config/`

| 文件 | 作用 | Agent 复核后是否常改 |
|------|------|---------------------|
| `field_ontology.yaml` | 核心字段语义簇（项目代码、日期、信用代码…） | 新域必改 |
| `stage_alignment.yaml` | 逻辑「项目阶段」与探查 lifecycle 对齐 | 有阶段维度时改 |
| `scoring_weights.yaml` | 表/字段/主表评分权重、PK 占位惩罚 | 偶尔改 |
| `table_rules.yaml` | 噪声表、主表覆盖、实体簇奖惩 | **常改** |
| `sql_generation.yaml` | SQL 目标 schema、置信度阈值、Agent CSV 名 | 偶尔改 |
| `llm_review.yaml` | 外部 API（默认 `enabled: false`） | 一般不改 |

---

## 4. 前置条件

### 4.1 环境与依赖

- Python 3.x（Windows 可用 `WindowsApps\python.exe`）
- 项目依赖：`pyyaml`、`openpyxl`、`sqlalchemy` 等（与探查主工程一致）
- PostgreSQL 探查库：`config.py` / `.env` 中 `SQLALCHEMY_DATABASE_URI` 可连

### 4.2 数据与探查

| 条件 | 说明 |
|------|------|
| 逻辑模型 Excel | 权威字段清单；含实体（阶段/环节/事件/表中文名）、字段 code、中文注释、类型 |
| 物理候选池 | 参考实现：`public` 下 `BASE TABLE` 且 `row_count > 0` |
| 探查任务已完成 | 表级探查、字段质量、代码字段探查；否则映射无证据 |
| 可选 distinct | PK 全量 distinct 用于关系分析（耗时长） |

### 4.3 一键前置检查

在项目根目录：

```bash
python scripts/check_physical_mapping_prereqs.py
```

检查项包括：`domain-profile` 存在、逻辑 Excel、流水线入口、`config/*.yaml`、DB 连通、候选表数量、是否已有映射 Excel。

---

## 5. 完整工作流（Phase 0–5）

### Phase 0：确认配置与前置

- [ ] 核对 `.cursor/skill-config.yaml` 中 `project_root`
- [ ] 核对 `domain-profile` 中 Excel 与产物路径
- [ ] 运行 `check_physical_mapping_prereqs.py`
- [ ] 确认探查任务已覆盖目标数据源

### Phase 1：规则流水线（初稿）

在项目根目录：

```bash
python output/physical_mapping/run_mapping.py
```

| 参数 | 说明 |
|------|------|
| （默认） | 规则引擎 + Agent 复核包 + 终版 Excel；**不**调外部 LLM |
| `--skip-llm` | 与默认相同 |
| `--use-external-llm` | 启用 `llm_review.yaml` + `.env` API（无人值守批处理才用） |

**控制台阶段**（约 5–10 分钟）：

| 步骤 | 内容 |
|------|------|
| 0/8 | 解析逻辑模型 → `intermediate/01_*.json` |
| 1/8 | 加载物理元数据与探查证据 |
| 2/8 | 预计算关系（Top80 枢纽） |
| 3/8 | 阶段 0 语义画像 |
| 4/8 | 逻辑表 Top3 + **主表裁定** |
| 5/8 | 精算关系（PK 全量 distinct） |
| 6/8 | 字段映射 + 模型变更标记 |
| 7/8 | 生成 Agent 复核包 |
| 8/8 | 导出终版 +（可选）SQL 生成 |

**主要产出（lifecycle-fgw 文件名）**：

| 产物 | 路径 | 用途 |
|------|------|------|
| 映射终版 | `output/项目全生命周期-物理模型映射.xlsx` | 主交付；多 Sheet |
| 规则初版 | `output/项目全生命周期-物理模型映射-规则初版.xlsx` | 与终版对照 |
| 质量摘要 | `output/物理模型映射-质量摘要.json` | 自动化指标 |
| 待复核清单 | `output/物理模型映射-待复核清单.csv` | P0/P1 工单 |
| Agent 复核包 | `output/物理模型映射-Agent复核包.md` | **Agent 输入** |
| 规则复核模板 | `output/物理模型映射-复核报告.md` | 统计模板（非 Agent 版） |
| 主表元数据 | `output/physical_mapping/intermediate/03_primary_tables.json` | disputed 主表 |
| 表级评分 | `output/physical_mapping/intermediate/03_table_scores.json` | 审计 |

**Excel 主要 Sheet**：

- 物理模型字段映射
- 逻辑表候选物理表 Top3
- 字段候选 Top3
- 模型变更建议
- 现场关系分析
- 待复核与风险项
- 实体主表裁定
- 评分口径说明

**初稿指标解读（勿误判）**：

- `field_mapped_non_pending_ratio` 高 **不等于** 可终版（可能含 `ID`/`SEQ_ID` 占位映射）
- 关注 `primary_table_concentration_ratio`、`field_high_confidence_ratio`、`p0_issue_count`

### Phase 2：Cursor Agent 深度复核

**输入（建议 @ 引用）**：

1. `output/物理模型映射-Agent复核包.md`
2. `output/项目全生命周期-物理模型映射.xlsx`
3. `output/physical_mapping/intermediate/03_primary_tables.json`
4. （可选）`output/物理模型映射-待复核清单.csv`

**推荐对话示例**：

```text
@output/物理模型映射-Agent复核包.md
@output/项目全生命周期-物理模型映射.xlsx

请按 physical-model-design Skill 做深度复核（不使用项目外部 AI API）：

1. 输出 output/物理模型映射-复核报告-Agent.md
2. 输出 output/物理模型映射-主表裁定-Agent.json（disputed 实体）
3. 输出 output/物理模型映射-字段纠正-Agent.csv（P0 误映射与待补采）

请区分：表级主表错误 vs 字段 PK 占位；并给出 table_rules.yaml 可落地的修改建议。
```

**Agent 应交付**：

| 文件 | 内容 |
|------|------|
| `物理模型映射-复核报告-Agent.md` | 总体结论、指标对比、表级/字段级问题、P0 清单、下轮规则建议 |
| `物理模型映射-主表裁定-Agent.json` | `keep` / `change` / `reject_pending` + 理由 |
| `物理模型映射-字段纠正-Agent.csv` | 逻辑表+字段 → 建议物理表.字段或待补采 |

报告结构可参考 Skill 内 `templates/agent-review-report.md`。

### Phase 3：规则回写与二跑

根据 Agent 报告修改 [`output/physical_mapping/config/table_rules.yaml`](../../output/physical_mapping/config/table_rules.yaml) 等，常见模式：

| Agent 结论 | YAML 操作 |
|------------|-----------|
| 噪声表误入 Top1 | `noise_table_substrings` 增加片段 |
| 改选主表 | `primary_overrides: { entity_code: TABLE_NAME }` |
| 同类实体统一纠偏 | `acceptance_entity_codes` + prefer/avoid 表 |
| VOID/废弃表 | `void_penalty_entity_codes` + `penalty_table_substrings.void` |
| PK 占位过多 | 提高 `scoring_weights.yaml` → `field_score.pk_placeholder_penalty` |

修改后**重跑 Phase 1**：

```bash
python output/physical_mapping/run_mapping.py
```

对比两次 `物理模型映射-质量摘要.json`：期望 **P0 下降**、**主表集中度上升**、待复核清单中**无显然噪声表**。

lifecycle-fgw 已验证过的规则范例见 Skill：`examples/lifecycle-fgw/table_rules.notes.md`（**勿照抄到新域**）。

### Phase 4：SQL 落地（PostgreSQL）

**前提**：映射 Excel 经业务/Agent 确认为「可落地底稿或终版」。

```bash
python output/physical_mapping/generate_sql.py
```

（`run_mapping.py` 末尾也会调用同一生成器。）

**产出目录**：`output/physical_mapping/sql/`

| 路径 | 说明 |
|------|------|
| `ddl/00_create_schema.sql` | 创建 `dm_lifecycle`（或 domain-profile 中的 schema） |
| `ddl/<entity_code>.sql` | 每张逻辑实体表 DDL + 列注释 |
| `cleanse/<entity_code>.sql` | `INSERT INTO … SELECT …` 清洗语句 |
| `manifest.json` | 实体数、每表可映射字段数 |
| `README.md` | SQL 目录说明 |

**SQL 生成规则摘要**（见 `config/sql_generation.yaml`）：

- 源表默认 `{source_schema}.{table_name}`（小写）
- 置信度低于阈值或「待补采」→ `NULL::type` 占位
- 应用 Agent 字段纠正 CSV 中标记为待补采的列
- 跨表字段：`LEFT JOIN`，默认按 `join_keys` 第一项（如 `project_code`）关联

**库内执行建议顺序**：

```bash
psql -d your_db -f output/physical_mapping/sql/ddl/00_create_schema.sql
psql -d your_db -f output/physical_mapping/sql/ddl/xiang_mu_ji_ben_xin_xi_biao.sql
# … 其余 ddl …
TRUNCATE dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao;
psql -d your_db -f output/physical_mapping/sql/cleanse/xiang_mu_ji_ben_xin_xi_biao.sql
```

执行前务必抽检：JOIN 键是否正确、待补采列比例是否可接受。

### Phase 5：验收与交付

对照 Skill `quality-gates.md` 与 domain-profile 中 `quality_gates`：

| 指标 | 默认目标 | 说明 |
|------|----------|------|
| `primary_table_concentration_ratio` | ≥ 0.80 | 字段落在实体主表上的比例 |
| `field_high_confidence_ratio` | ≥ 0.50 | 综合置信 ≥78% |
| `p0_issue_count` | 相对上版下降 | 待复核 P0 数 |
| 噪声表 | 0 | 待复核中不应出现已知的电商/配置噪声表 |

**交付物清单**：

- [ ] 映射终版 Excel
- [ ] Agent 复核报告（`-复核报告-Agent.md`）
- [ ] 待复核清单（未关闭 P0 需说明）
- [ ] SQL 目录 + manifest
- [ ] （若要求）业务签字 / 映射终版确认记录

**不可宣称「终版」的情况**（任一命中即标为工作底稿）：

- 核心实体主表仍为 VOID/废弃/错域表
- 大量 `ID`/`SEQ_ID` 承载业务字段且未标待补采
- 清洗 SQL JOIN 未经 DBA 确认即上生产
- 未做 Agent 深度复核

---

## 6. 新业务域接入（概要）

完整步骤见 Skill：`new-domain-checklist.md`。概要：

1. 确定 `domain_slug`，复制 `templates/domain-profile.example.yaml` → `config/domain-profile.{slug}.yaml`
2. 准备逻辑模型 Excel 与 `field_ontology.yaml`、`stage_alignment.yaml`
3. 复制或 fork `output/physical_mapping/` 为独立流水线目录（或共用目录仅换 config）
4. 更新 `.cursor/skill-config.yaml` 的 `model_pack` 与 `domain_profile`
5. 跑通 Phase 1 → Agent 复核 → 规则固化 → SQL → 验收
6. 可选：在 Skill `examples/{slug}/` 添加黄金样例 1–2 个实体

**禁止**：将 lifecycle 的 `PROJECT_RECORD_INFO`、`primary_overrides` 等条目复制到无关业务域。

---

## 7. 常见问题

### 7.1 流水线跑很久，卡在哪？

通常耗时在 **[2/8] 预计算关系** 与 **[5/8] PK 全量 distinct**。属正常；全库 800+ 表、1159 逻辑字段时约 7–10 分钟。

### 7.2 Agent 复核要不要配 Kimi / 讯飞 API？

**不需要。** 深度语义复核默认用 **Cursor 对话内 Agent**。仅无人值守批处理才考虑 `--use-external-llm`。

### 7.3 非待补采 95% 为什么还不能交付？

规则可能把 `ID`/`SEQ_ID` 等高完整率但语义错误的字段也映射上了。必须看 Agent 报告与 P0 清单、高置信占比。

### 7.4 清洗 SQL 的 JOIN 不对怎么办？

在 `domain-profile` 调整 `join_keys`；或在 `generate_model_sql.py` 增强实体级 JOIN 配置（代码改造）。上线前必须对样例实体手工跑 `EXPLAIN` / 行数抽检。

### 7.5 同一中文表名、不同阶段两个实体？

逻辑模型按 `(阶段, 环节, 事件, 表中文名)` 区分，对应不同 `entity_code` 与不同主表策略（lifecycle 中「项目基本信息表」前期用 `DC_PROJECT`、立项用 `PROJECT_INFO`）。文档化双主表策略，勿强行合并。

### 7.6 与 `tools/` 下旧脚本关系？

本流水线**独立于** `tools/generate_project_lifecycle_physical_mapping.py` 等；方案说明见 [`output/项目全生命周期-物理模型映射方案.md`](../../output/项目全生命周期-物理模型映射方案.md) §0。

---

## 8. 相关文档索引

| 文档 | 路径 |
|------|------|
| 映射方案（架构与评分） | [`output/项目全生命周期-物理模型映射方案.md`](../../output/项目全生命周期-物理模型映射方案.md) |
| 流水线 README | [`output/physical_mapping/README.md`](../../output/physical_mapping/README.md) |
| Agent 复核说明 | [`output/physical_mapping/agent_review/README.md`](../../output/physical_mapping/agent_review/README.md) |
| Skill 主文件 | `~/.cursor/skills/physical-model-design/SKILL.md` |
| lifecycle 样例 | `~/.cursor/skills/physical-model-design/examples/lifecycle-fgw/` |
| 前置检查脚本 | [`scripts/check_physical_mapping_prereqs.py`](../../scripts/check_physical_mapping_prereqs.py) |

---

## 9. 快速命令备忘

```bash
# 前置检查
python scripts/check_physical_mapping_prereqs.py

# 规则映射（初稿 / 重跑）
python output/physical_mapping/run_mapping.py

# 仅生成 SQL（映射 Excel 已存在时）
python output/physical_mapping/generate_sql.py

# 可选：外部 LLM（不推荐为默认）
python output/physical_mapping/run_mapping.py --use-external-llm
```

Cursor 对话：@ `output/物理模型映射-Agent复核包.md` + 说明「按 physical-model-design Skill 深度复核」。

---

*文档版本：与 physical-model-design Skill 及 lifecycle-fgw 参考实现对齐；换域时请同步更新 `domain-profile` 与本文 §3 示例路径。*
