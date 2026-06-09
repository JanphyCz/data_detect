# 重大项目 DWD（zdxmddxxkb）空结果诊断

> 数据源 `DS-20260403-B4160994` · 探查日期 2026-06-03  
> **关联键证据（权威）**：`point_join_overlap_dfdv.json`（`datasource_fields_distinct_values` 全量去重值）  
> **已废弃**：`point_join_overlap.json`（`code_field_enum_values` Top1000，仅作历史对照）

## 1. 现象

`§2.1` 中若仍使用 `cpp.source_project_id` 关联，则 `history_stg`、`current_stg` 均为空 → 最终 `INSERT dwd_xmqsmzq_zdxmddxxkb` 无数据。  
当前 `项目全生命周期-项目调度模型-加工规则.sql` §2.1 已改为 `cpp.id`。

## 2. 先排除：ODS 是否为空

在排查 JOIN 前，请先执行：

```sql
SELECT 'cpp' AS t, COUNT(*) FROM ods.ods_xmqsmzq_com_point_plan_task_project
UNION ALL SELECT 'ip', COUNT(*) FROM ods.ods_xmqsmzq_com_project_dispatch_impl_point
UNION ALL SELECT 'hpt', COUNT(*) FROM ods.ods_xmqsmzq_com_project_dispatch_impl_history_point;
```

若此处为 0，需先跑 §1 贴源或检查 `ods_tdld` 同步，与 JOIN 无关。

探查库源表行数（参考）：计划 3949、当前进展 555、历史 21500。

## 3. 根因结论（JOIN 键错误）

证据表：`datasource_fields_distinct_values`（经 `datasource_fields` + `datasource_tables` 按 `field_id` 关联）。  
重算脚本：`scripts/_analyze_point_join_dfdv.py` → `config/point_join_overlap_dfdv.json`。

| 链路 | 当前 SQL 写法 | 枚举交集（全量 distinct） | 结论 |
|------|---------------|---------------------------|------|
| **历史** | `hpt.project_id = cpp.source_project_id` | **0**（2268 × 2161） | **错误**：历史 `PROJECT_ID` 不对齐储备库 ID |
| **历史（修正）** | `hpt.project_id = cpp.id` | **2161**，B 侧 **100%**（2161/2161） | **正确**：历史侧 `PROJECT_ID` 全部为计划表 `ID` 子集（FK⊆PK） |
| **当前** | `ip.project_id = cpp.source_project_id` | **0**（2268 × 555） | **错误**：`INNER JOIN` 无法匹配 |
| **当前（修正）** | `ip.project_id = cpp.id` | **555**，B 侧 **100%**（555/555） | **正确**：当前调度 `PROJECT_ID` 全部落在计划 `ID` 上 |
| **桥表** | `ipp.source_id = ip.project_id` 等 | 与 `ISSUED_PROJECT.SOURCE_ID`（66515 值域）**0 交集** | 省重点不宜照搬大中型 `ISSUED_PROJECT` 桥表 |

### 3.0 与旧 Top1000 探查的差异（为何必须换表）

| 指标 | `code_field_enum_values`（已废弃） | `datasource_fields_distinct_values`（权威） |
|------|-----------------------------------|------------------------------------------|
| 计划 `ID` 样本量 | 1000（截断） | **3942**（全量） |
| 历史 `PROJECT_ID` | 1000（截断） | **2161**（全量） |
| 历史修正交集率 | 326/1000 ≈ **32.6%**（低估） | 2161/2161 B 侧 **100%** |
| 当前修正交集率 | 141/555 ≈ **25.4%** | 555/555 B 侧 **100%** |

表间关系 / JOIN 键验证**必须**使用 `datasource_fields_distinct_values`；`code_field_enum_values` 仅适用于单字段码值分布、标准码匹配等场景。

### 3.1 字段语义与元数据注释不一致

| 字段 | 元数据中文 | 样例形态 | 实际应对齐 |
|------|------------|----------|------------|
| `HISTORY_POINT.PROJECT_ID` | 储备项目 id | UUID | **`POINT_PLAN.ID`** |
| `IMPL_POINT.PROJECT_ID` | 储备项目 id | UUID/HEX | **`POINT_PLAN.ID`**（非 `SOURCE_PROJECT_ID`） |
| `IMPL_POINT.SOURCE_ID` | 来源项目 id | 与计划 `ID` **0 交集** | 勿用于计划关联 |
| `POINT_PLAN.SOURCE_PROJECT_ID` | 储备库 id | 32 位大写 HEX | 仅用于对接储备/赋码（投贷联动 `LEFT JOIN`） |

投贷联动宽表 `dispatch_latest` 使用 `SOURCE_PROJECT_ID = PROJECT_ID` 为 **LEFT JOIN**，允许不匹配；本模型 **INNER JOIN** 会暴露键错误。

### 3.2 与大中型链路的类比

| 大中型（正确） | 重大项目（应改为） |
|----------------|-------------------|
| `HISTORY_LARGE.PROJECT_ID` = `MAJOR_PLAN.**ID**` | `HISTORY_POINT.PROJECT_ID` = `POINT_PLAN.**ID**` |
| `IMPL_MAJOR.PROJECT_ID` = `MAJOR_PLAN.**SOURCE_PROJECT_ID**` | 不宜用储备键；`IMPL_POINT.PROJECT_ID` = `POINT_PLAN.**ID**` |
| 当前经 `ISSUED_PROJECT` + `type/status` | 当前优先 `IMPL_POINT.TASK_ISSUED_ID` → `TASK_ISSUED` |

## 4. `current_stg` 为空的叠加因素

1. **主关联错误**（若未改 SQL）：`ip.project_id = cpp.source_project_id` → 0 行。  
2. **桥表不适用**：`ISSUED_PROJECT.SOURCE_ID` 与省重点调度键 **无交集**。  
3. **覆盖范围小**：`IMPL_POINT` 仅 555 行，相对计划表 3949 行。  
4. **`TASK_ISSUED_ID` 几乎常量**：555 行仅 **1** 个取值，宜 `TASK_ISSUED_ID → TASK_ISSUED`，不必强行走大中型桥表。

## 5. 推荐 SQL 修正（摘要）

**历史段：**

```sql
INNER JOIN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point hpt
        ON hpt.project_id = cpp.id   -- 对齐计划主键 ID，非 source_project_id
```

**当前段：**

```sql
INNER JOIN ods.ods_xmqsmzq_com_project_dispatch_impl_point ip
        ON ip.project_id = cpp.id
LEFT JOIN ods.ods_xmqsmzq_com_dispatch_task_issued cdti
       ON cdti.id = NULLIF(TRIM(ip.task_issued_id), '')
WHERE cdti.task_number IS NOT NULL
```

（已写入 `项目全生命周期-项目调度模型-加工规则.sql` §2.1。）

## 6. 实库补验 SQL（ZDK_SC / ods_tdld）

```sql
-- 历史：错误键 vs 正确键匹配率
SELECT COUNT(*) AS hist_rows,
       COUNT(cpp1.id) AS wrong_join,
       COUNT(cpp2.id) AS fix_join
FROM ods_tdld_com_project_dispatch_impl_history_point hpt
LEFT JOIN ods_tdld_com_point_plan_task_project cpp1
       ON cpp1.source_project_id = hpt.project_id
LEFT JOIN ods_tdld_com_point_plan_task_project cpp2
       ON cpp2.id = hpt.project_id;

-- 当前：错误键 vs 正确键
SELECT COUNT(*) AS impl_rows,
       COUNT(cpp1.id) AS wrong_join,
       COUNT(cpp2.id) AS fix_join
FROM ods_tdld_com_project_dispatch_impl_point ip
LEFT JOIN ods_tdld_com_point_plan_task_project cpp1
       ON cpp1.source_project_id = ip.project_id
LEFT JOIN ods_tdld_com_point_plan_task_project cpp2
       ON cpp2.id = ip.project_id;
```

预期：`wrong_join` ≈ 0，`fix_join` > 0。

## 7. 附件索引

| 文件 | 说明 |
|------|------|
| `point_join_overlap_dfdv.json` | 全量 distinct 交集（**采用**） |
| `point_join_overlap.json` | Top1000 枚举（**已废弃**，勿用于 JOIN 裁定） |
| `point_join_analysis.json` | 字段样例/形态分析（辅助，非交集证据） |
