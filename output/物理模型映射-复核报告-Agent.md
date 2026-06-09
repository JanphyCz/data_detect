# 物理模型映射 — Cursor Agent 深度复核报告（重跑后）

> **复核批次**：规则 V2 + `table_rules.yaml` 落地后第二次全量跑数（2026-05-27）  
> **依据**：`物理模型映射-质量摘要.json`、`物理模型映射-Agent复核包.md`、`03_primary_tables.json`、`物理模型映射-待复核清单.csv`  
> **对照基线**：Agent 首轮复核（规则调整前，约 2026-05-22）

---

## 1. 总体结论

本次重跑**成功完成**，映射结果较首轮 Agent 复核前**明显改善**，已具备「业务评审底稿」价值，但**字段级可用率**仍受 PK 占位、跨表分散、部分非发改表渗入 Top3 影响，尚不能作为终版签字稿。

**一句话**：主表方向大体正确（归属/批复/投资/竣工验收多已对齐），噪声电商表已从待复核清单消失；下一步应收紧 **采购/系统配置类表** 噪声、强化 **主表域内字段映射**（减少 `PROJECT_FUNDS_PAY_INFO.ID` 类跨表占位）。

---

## 2. 三轮指标对比

| 指标 | 规则调整前（基线） | 规则调整后（上轮） | **本次重跑** | 趋势 |
|------|-------------------|-------------------|--------------|------|
| 物理表候选池 | 825 | 825 | **905** | 库内表增多 |
| 非待补采占比 | 95.4% | 95.9% | **95.3%** | 持平 |
| 高置信(≥78%) | 16.7% | 15.3% | **15.2%** | 仍偏低 |
| **主表字段集中度** | 50.8% | 64.6% | **64.6%** | **+13.8pt**（已稳住） |
| 待复核总数 | 1045 | 1076 | **1032** | 略降 |
| **P0 项** | 620 | 670→495 | **495** | **-125** |
| 主表 disputed 数 | ~45 | ~45 | **~32** | 减少 |
| 删除-待确认 | 0 | 10 | **11** | 开始生效 |
| 补充-待确认 | 0 | 1268 | **1367** | 主表集中后补充增多 |

---

## 3. 规则落地效果（已验证）

### 3.1 已达成（与 Agent 首轮建议一致）

| 逻辑实体 | 调整前主表 | **当前主表** | 状态 |
|----------|------------|--------------|------|
| 项目归属责任信息表 | `PROJECT_APPROVE_VOID` | **`PROJECT_RECORD_INFO`** | 已落实，`disputed: false` |
| 项目批复概要信息表 | `PROJECT_APPROVE_VOID` | **`PROJECT_RECORD_INFO`** | 已落实 |
| 项目投资信息表 | `COM_POINT_PLAN_TASK_PROJECT` | **`COM_RESERVE_PLAN_TASK_PROJECT`** | 已落实 |
| 备案项目变更情况表 | `productcode` | **`PROJECT_RECORD_INFO`** | 噪声表已剔除；主表为 RECORD（见 §4.2） |
| 人防/档案/消防等竣工验收子表 | `PROJECT_FUNDS_PAY_INFO` | **`PROJECT_BATCH_SAVE`** | 已落实，如人防验收 `disputed: false` |
| 项目后评价信息表 | 竞争 FUNDS/BATCH | **`PROJECT_BATCH_SAVE`** | 主表正确 |
| 前期谋划·项目基本信息表 | `DC_PROJECT` | **`DC_PROJECT`** | 维持 |

**待复核清单中已不再出现**：`productcode`、`net_set_*`、`PROJECT_APPROVE_VOID`（全文检索为 0）。

### 3.2 字段级改善示例

| 逻辑字段 | 调整前 | **当前（节选）** |
|----------|--------|------------------|
| 项目法人社会统一信用代码 | `DC_PROJECT.SEQ_ID` | **`DC_PROJECT.LEREP_CERTNO`**（P1，63.5%） |
| 项目代码/主键（归属表） | 分散 VOID/RECORD | **统一在 `PROJECT_RECORD_INFO.PROJECT_CODE/PROJECT_ID`** |

---

## 4. 仍须关注的问题

### 4.1 主表竞争（32 项，见复核包 §2）

典型模式：

1. **ZX 簇**：许可/备案/招标类实体 — `ZX_PROJECT_BASIC_INFO` vs `ZX_PROJECT` vs `ZX_FEEDBACK_LIST`  
   **Agent 裁定**：维持 `ZX_PROJECT_BASIC_INFO` 为主表；事项类字段优先在 `ZX_PROJECT` 或事项扩展表二轮映射。

2. **用地预审（同名两实体）**  
   - 一实体：`PROJECT_RECORD_INFO`（覆盖率 1.0）  
   - 另一实体：`PROJECT_REGISTER_APPLY_USER`  
   **须按逻辑模型「阶段+环节+事件」区分**，不可合并为一张表。

3. **施工建设·审核类**（人防审核、施工图审查等）  
   当前主表多为 **`INVESTMENT_PROJECT_BASIC_INFO`**，候选含 `sys_indicator`（10 行）— 配置表噪声。  
   **建议**：将 `sys_indicator`、`screen_production_*` 加入 `table_rules.yaml` 噪声列表。

4. **竣工验收备案信息表**  
   当前主表 **`PROJECT_RECORD_INFO`**（35 万行），Agent 上轮建议 **`PROJECT_RECONNECTION`**。  
   **建议**：在 `primary_overrides` 中增加 `jun_gong_yan_shou_bei_an_xin_xi_biao → PROJECT_RECONNECTION` 后重跑。

### 4.2 备案项目变更情况表

主表已从 `productcode` 改为 `PROJECT_RECORD_INFO`，但字段覆盖率仅 **~33%**，Top3 仍可能出现 `screen_production_class_set`（6 行）等无关表。  
**建议**：业务侧确认是否存在专用「备案变更」物理表；若无，多数字段标 **待补采**，勿强行映射 RECORD 通用列。

### 4.3 字段级：PK/ID 占位（P0/P1 仍多）

| 模式 | 示例 | 建议 |
|------|------|------|
| `SEQ_ID` 承载业务字段 | 立项阶段 `PROJECT_INFO.SEQ_ID`（面积、更新人等） | 加大 `pk_placeholder_penalty` 或低于 0.55 直接待补采 |
| 主表正确、字段跨表 | 后评价主表 `PROJECT_BATCH_SAVE`，多数字段落在 **`PROJECT_FUNDS_PAY_INFO.ID`** | 限制：非高语义跨表（<0.88）且物理列为 PK 时不得跨出主表 |
| 采购扩展域 | `cg_biaoduaninfo_forest.area` ← 拟用地面积 | 将 `cg_` 前缀表列入噪声或「仅招标公告实体可用」白名单 |

### 4.4 模型变更 Sheet

- **删除-待确认**：11 条（已启动）  
- **补充-待确认**：1367 条 — 主表集中后从主表挖掘「逻辑模型未列」字段，**需人工筛减**，不宜全量采纳。

---

## 5. 主表裁定（本轮 · 仅列变更/争议）

完整历史见 `物理模型映射-主表裁定-Agent.json`；下表为相对**上轮 Agent 裁定**的补充/修正。

| 逻辑信息表 | 当前规则主表 | Agent 建议 | 置信度 | 说明 |
|------------|--------------|------------|--------|------|
| 竣工验收备案信息表 | PROJECT_RECORD_INFO | **PROJECT_RECONNECTION** | 72% | 备案语义，非通用 RECORD |
| 施工招标公告信息表 | PROJECT_DOC_INFO | **维持**；候选 `cg_biaoduaninfo` 仅作扩展 | 70% | 文档表合理，采购表需降噪 |
| 人防/施工图/消防/节能审核 | INVESTMENT_PROJECT_BASIC_INFO | **维持但复核字段** | 65% | 剔除 sys_indicator 候选 |
| 项目用地预审（两实体） | RECORD / REGISTER_APPLY_USER | **分实体维持** | 75% | 禁止合并 |
| 备案项目变更 | PROJECT_RECORD_INFO | **主表暂保留**；字段大量待补采 | 60% | 缺专用变更表 |

其余 ZX 簇、参建单位（`REGION_PROJECT_LEREP_INFO`）、前期 `DC_PROJECT` 等 — **维持当前规则结果**。

---

## 6. 优先人工复核（P0 · Top 10 类）

1. **项目归属/批复**：`PROJECT_RECORD_INFO.ID` 承载办理机关、结果、附件等（应找业务列或待补采）  
2. **项目后评价**：主表 BATCH，字段勿落在 FUNDS_PAY 的 ID  
3. **用地预审**：`cg_biaoduaninfo_forest` 扩展映射  
4. **立项项目基本信息**：`PROJECT_INFO.SEQ_ID` 批量占位  
5. **备案项目变更**：是否确有物理变更表  
6. **竣工验收备案**：主表是否改为 RECONNECTION  
7. **双 PROJECT_INFO 数据源**（94 万 vs 64 万行）— 业务确认取数口径  
8. **补充-待确认 1367 条** — 按实体抽样 10% 审核  
9. **删除-待确认 11 条** — 确认是否从逻辑模型删除  
10. **同一中文表名、不同阶段**（基本表）— 文档化双主表策略  

---

## 7. 建议的下一轮规则微调（可选，Agent 模式可代改）

```yaml
# table_rules.yaml 建议追加
noise_table_substrings:
  - sys_indicator
  - screen_production
  - cg_biaoduan
primary_overrides:
  jun_gong_yan_shou_bei_an_xin_xi_biao: PROJECT_RECONNECTION
```

```yaml
# scoring_weights.yaml
field_score:
  pk_placeholder_penalty: 0.52   # 从 0.42 提高
```

并增加：**主表域约束** — 当 `combined < 0.65` 且推荐字段不在 `实体主表` 上时，优先在主表内重搜，再允许跨表。

---

## 8. 交付物索引

| 文件 | 用途 |
|------|------|
| `项目全生命周期-物理模型映射.xlsx` | 业务评审主文件 |
| `物理模型映射-待复核清单.csv` | P0/P1 工单（495 P0） |
| `物理模型映射-Agent复核包.md` | 机器可读摘要 |
| `physical_model_mapping/intermediate/03_primary_tables.json` | 主表裁定明细 |
| 本报告 | Agent 深度结论与对比 |

---

## 9. 质量门禁对照

| 门禁 | 目标 | 本次 | 判定 |
|------|------|------|------|
| Top1 表级覆盖 | ≥80% | 未单独统计 | 主表争议降至 32，**趋近达标** |
| 核心字段非待补采 | ≥75% | 95.3%（含占位） | **名义达标、实质不足** |
| 高置信占比 | ≥50% | 15.2% | **未达标** |

---

*本报告由 Cursor Agent 基于重跑产出生成；若采纳 §7 微调，请再执行 `python output/physical_mapping/run_mapping.py` 并复阅 P0 是否下降。*
