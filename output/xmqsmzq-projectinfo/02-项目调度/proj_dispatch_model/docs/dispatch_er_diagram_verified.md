# sql-3 调度域 ER 图（探查验证版）

- **数据源**：发改-重大项目调度管理系统库（`DS-20260403-B4160994`）
- **探查导出**：`output/proj_dispatch_model/data/dispatch_er_probe_export.json`（2026-05-27，229 字段）
- **说明**：边线置信度来自 `code_field_probe_results` + `data_quality_results` + `table_level_probe_results`；**六表之间无** `table_relations` 记录，**无** `02_relation_candidates` 高交集边（仅对外部 `DC_PROJECT` 弱关联）。

---

## 一、各表逻辑主键 / 逻辑外键（代码字段探查）

| 表名 | 行数(探查) | 逻辑主键(字段探查) | 逻辑外键(字段探查) |
|------|------------|-------------------|-------------------|
| `COM_MAJOR_PLAN_TASK_PROJECT` | 34,386 | **ID** | SOURCE_PROJECT_ID, CREATE_USER_ID 等 |
| `COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE` | 190,781 | **ID**, **SOURCE_ID**（均 100% 唯一） | PROJECT_ID, **TASK_ISSUED_ID** |
| `COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR` | 789,130 | **ID** | PROJECT_ID, **TASK_ISSUED_ID** |
| `COM_PROJECT_DISPATCH_IMPL_MAJOR` | 27,984 | **ID**, PROJECT_ID | （无 TASK_ISSUED_ID 有效值） |
| `COM_DISPATCH_TASK_ISSUED` | **224** | **ID** | DISPATCH_TASK_ID 等 |
| `COM_DISPATCH_TASK_ISSUED_PROJECT` | 850,852 | **ID** | **SOURCE_ID**, **DISPATCH_TASK_ISSUED_ID**, PROJECT_ID 等 |

### 关键字段唯一率（质量探查）

| 表 | 字段 | 唯一率 | 子类型 | 对 JOIN 的含义 |
|----|------|--------|--------|----------------|
| `COM_DISPATCH_TASK_ISSUED` | **ID** | 100% | LOGICAL_PRIMARY_KEY | 任务下发主键，可作关联目标 |
| `COM_DISPATCH_TASK_ISSUED` | **TASK_NUMBER** | **36.61%**（82/224） | STANDARD_CODE | **禁止**作 JOIN 键 |
| `COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR` | **TASK_NUMBER** | **0.01%** | STANDARD_CODE | **禁止**作 JOIN 键 |
| `COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE` | **TASK_NUMBER** | **0.03%** | STANDARD_CODE | **禁止** |
| `COM_DISPATCH_TASK_ISSUED_PROJECT` | **TASK_NUMBER** | **0.01%** | STANDARD_CODE | **禁止** |
| `COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE` | **SOURCE_ID** | **100%** | LOGICAL_PRIMARY_KEY | 与 ID 同表全唯一；SQL 按 `= HISTORY_MAJOR.ID` 使用，需实库验证交集 |
| `COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE` | **PROJECT_ID** | 10.9% | LOGICAL_FOREIGN_KEY | → 计划项目，一对多 |
| `COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR` | **TASK_ISSUED_ID** | 0.03%（198 个取值） | LOGICAL_FOREIGN_KEY | 多行→同一任务，应对 `TASK_ISSUED.ID` |
| `COM_PROJECT_DISPATCH_IMPL_MAJOR` | **TASK_ISSUED_ID** | **0%（全空）** | EMPTY_FIELD | 当前段不宜仅依赖该字段 |
| `COM_MAJOR_PLAN_TASK_PROJECT` | **SOURCE_PROJECT_ID** | 59.71% | LOGICAL_FOREIGN_KEY | → `IMPL_MAJOR.PROJECT_ID`（探查支持，非 100%） |

---

## 二、sql-3 各 JOIN 边 — 探查验证结论

| # | 关系 | 探查结论 | 置信度 | 建议 |
|---|------|----------|--------|------|
| 1 | `MAJOR_PLAN.ID` = `HISTORY_LARGE.PROJECT_ID` | 两端均为 `*_ID` 命名；`PROJECT_ID` 为逻辑外键；计划侧 `ID` 为逻辑主键 | **中高** | 保留；一对多 |
| 2 | `HISTORY_LARGE.SOURCE_ID` = `HISTORY_MAJOR.ID` | 两端在各自表内均 **100% 唯一**；中文名写「来源项目id」与 SQL 语义冲突 | **中**（需实库 `match_rate`） | 保留 SQL 写法，业务库验证交集率 |
| 3 | `HISTORY_MAJOR.TASK_ISSUED_ID` = `TASK_ISSUED.ID` | 均为逻辑外键/主键；`TASK_ISSUED` 仅 **224** 行，`TASK_ISSUED_ID` 约 **198** 个取值 | **高** | **必须用 ID**，禁止 `TASK_NUMBER` |
| 4 | `MAJOR_PLAN.SOURCE_PROJECT_ID` = `IMPL_MAJOR.PROJECT_ID` | 均为 `*_ID`；`SOURCE_PROJECT_ID` 为逻辑外键 | **中高** | 保留 |
| 5 | `IMPL_MAJOR.TASK_ISSUED_ID` = `TASK_ISSUED.ID` | 探查显示 `TASK_ISSUED_ID` **全空** | **低** | 当前段需备用关联或清洗后再用 |
| 6 | `ISSUED_PROJECT.DISPATCH_TASK_ISSUED_ID` = `TASK_ISSUED.ID` | 逻辑外键 + 目标逻辑主键 | **高** | 桥表→任务主表 |
| 7 | `ISSUED_PROJECT.SOURCE_ID` = `IMPL_MAJOR.PROJECT_ID` | 逻辑外键命名一致；`ISSUED_PROJECT` 行数大，仅 `SOURCE_ID` 会扇出 | **中** | 与 `DISPATCH_TASK_ISSUED_ID` **同时**约束 |

**枚举交集（`02_relation_candidates`）**：`HISTORY_MAJOR.PROJECT_ID`、`ISSUED_PROJECT.SOURCE_ID` 等对 `DC_PROJECT.SEQ_ID` 的 `fk_in_pk_ratio` 仅约 **4%～9%**，**不能**用来证明 sql-3 内部六表互连。

---

## 三、ER 图（Mermaid，线型=置信度）

```mermaid
erDiagram
    COM_MAJOR_PLAN_TASK_PROJECT {
        varchar ID PK "逻辑主键 唯一率100%"
        varchar SOURCE_PROJECT_ID FK "逻辑外键 唯一率59.7%"
        varchar PROJECT_NAME
    }

    COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE {
        varchar ID PK "逻辑主键 唯一率100%"
        varchar SOURCE_ID UK "逻辑主键级唯一100% 注释来源项目id"
        varchar PROJECT_ID FK "逻辑外键 唯一率10.9%"
        varchar TASK_ISSUED_ID FK "逻辑外键 49个取值"
        varchar TASK_NUMBER "标准代码 唯一率0.03% 禁止JOIN"
    }

    COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR {
        varchar ID PK "逻辑主键"
        varchar PROJECT_ID FK
        varchar TASK_ISSUED_ID FK "198个取值 对224行任务表"
        varchar TASK_NUMBER "唯一率0.01% 禁止JOIN"
    }

    COM_PROJECT_DISPATCH_IMPL_MAJOR {
        varchar ID PK
        varchar PROJECT_ID PK "逻辑主键级唯一100%"
        varchar TASK_ISSUED_ID "探查全空"
    }

    COM_DISPATCH_TASK_ISSUED {
        varchar ID PK "逻辑主键 224行"
        varchar TASK_NUMBER "唯一率36.6% 禁止JOIN"
        varchar TYPE
        varchar STATUS
    }

    COM_DISPATCH_TASK_ISSUED_PROJECT {
        varchar ID PK
        varchar SOURCE_ID FK
        varchar DISPATCH_TASK_ISSUED_ID FK
        varchar TASK_NUMBER "唯一率0.01% 禁止JOIN"
    }

    COM_MAJOR_PLAN_TASK_PROJECT ||--o{ COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE : "ID=PROJECT_ID 中高"
    COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE ||--|| COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR : "SOURCE_ID=ID 中(名实冲突)"
    COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR }o--|| COM_DISPATCH_TASK_ISSUED : "TASK_ISSUED_ID=ID 高"
    COM_MAJOR_PLAN_TASK_PROJECT ||--o{ COM_PROJECT_DISPATCH_IMPL_MAJOR : "SOURCE_PROJECT_ID=PROJECT_ID 中高"
    COM_PROJECT_DISPATCH_IMPL_MAJOR }o--|| COM_DISPATCH_TASK_ISSUED : "TASK_ISSUED_ID=ID 低(字段空)"
    COM_PROJECT_DISPATCH_IMPL_MAJOR ||--o{ COM_DISPATCH_TASK_ISSUED_PROJECT : "PROJECT_ID=SOURCE_ID 中"
    COM_DISPATCH_TASK_ISSUED_PROJECT }o--|| COM_DISPATCH_TASK_ISSUED : "DISPATCH_TASK_ISSUED_ID=ID 高"
```

### 图例

| 线型 | 含义 |
|------|------|
| `\|\|--\|\|` | 探查支持 **1:1**（同表唯一键级） |
| `\|\|--o{` | **1:N**，质量/外键规则支持 |
| `}o--\|\|` | **N:1**，多行指向任务主表（224 行） |
| 虚线（文字说明） | 仅 SQL 约定，探查未做表间枚举证明 |

---

## 四、数据流（往期 / 当前）

```mermaid
flowchart TB
    subgraph 计划
        CP[COM_MAJOR_PLAN_TASK_PROJECT]
    end
    subgraph 往期
        LG[COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE]
        HM[COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR]
    end
    subgraph 当前
        CM[COM_PROJECT_DISPATCH_IMPL_MAJOR]
    end
    subgraph 任务
        TI[COM_DISPATCH_TASK_ISSUED 224行]
        IP[COM_DISPATCH_TASK_ISSUED_PROJECT]
    end

    CP -->|PROJECT_ID 1:N| LG
    LG -->|SOURCE_ID=ID 1:1| HM
    HM -->|TASK_ISSUED_ID N:1| TI
    CP -->|SOURCE_PROJECT_ID 1:N| CM
    CM -.->|TASK_ISSUED_ID 空| TI
    CM -->|PROJECT_ID| IP
    IP -->|DISPATCH_TASK_ISSUED_ID| TI
```

---

## 五、实库建议补验（业务库 ZDK_SC）

探查库元数据**不能**替代业务库枚举交集，建议在源库执行：

```sql
-- LARGE.SOURCE_ID 是否指向 MAJOR.ID
SELECT COUNT(*) AS cpd_cnt,
       COUNT(cpm.id) AS matched,
       ROUND(COUNT(cpm.id)::numeric / NULLIF(COUNT(*), 0), 4) AS match_rate
FROM com_project_dispatch_impl_history_large cpd
LEFT JOIN com_project_dispatch_impl_history_major cpm ON cpm.id = cpd.source_id;

-- 禁止：TASK_NUMBER 关联 TASK_ISSUED 行数膨胀
SELECT COUNT(*) FROM com_project_dispatch_impl_history_major cpm
JOIN com_dispatch_task_issued cdti ON cdti.task_number = cpm.task_number;

SELECT COUNT(*) FROM com_project_dispatch_impl_history_major cpm
LEFT JOIN com_dispatch_task_issued cdti ON cdti.id = cpm.task_issued_id;
```

---

## 六、重新导出探查

```bash
node output/proj_dispatch_model/scripts/probe/export_dispatch_er_probe.mjs
# 或
python output/proj_dispatch_model/scripts/probe/export_dispatch_er_probe.py
```

输出：`output/proj_dispatch_model/data/dispatch_er_probe_export.json`
