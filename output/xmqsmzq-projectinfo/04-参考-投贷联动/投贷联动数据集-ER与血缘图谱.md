# 投贷联动数据集 — 查询结果表 ER 图与血缘关系图谱

> 依据：`99_BACKUP/投贷联动数据集-加工规则.sql`  
> 说明：图中节点均为**数据表**（含 ODS 源表、DWD/ODS 结果宽表）；中文名来自 SQL 注释、探查语义卡（`00_table_semantic_cards.json`）及业务标签。  
> 中间 CTE（如 `reserve_latest`）在血缘图中以**加工步骤标注**于连线上，不单独建表节点。

---

## 1. 查询结果表清单

| 序号 | 结果表 | 中文名称 | 层级 | 颗粒度/说明 |
|------|--------|----------|------|-------------|
| 1 | `dwd_tdld_szdxmxxkb` | 省重点项目信息宽表 | DWD | 省重点项目 × 最新储备/调整/调度（按储备项目去重） |
| 2 | `dwd_tdld_tzxmjysspxx` | 投资项目建议书审批信息宽表 | DWD | 政府投资项目建议书审批事项 × 项目/单位/流程/批复/材料 |
| 3 | `dwd_tdld_sdzxxmxxkb` | 省大中型项目信息宽表 | DWD | 2026 年已报省大中型项目 × 资金/字典/赋码/调度联系人 |
| 4 | `dwd_tdld_sdzxxmddxxkb` | 省大中型项目调度信息宽表 | DWD | 项目 × 调度期次（`project_id + dispatch_period_no` 唯一，当前优先于往期） |
| 5 | `ods_tdld_xmjyspfxx` | 项目建议书批复信息表 | ODS | 文档解析结果按 `file_id` 宽表化（探查平台库） |

---

## 2. 全局血缘总览

```mermaid
flowchart TB
    subgraph DS1["数据源：重大项目库 (ods_tdld_)"]
        T1["ods_tdld_com_project_info<br/>储备项目信息表"]
        T2["ods_tdld_com_point_plan_task_project<br/>省重点项目表"]
        T3["ods_tdld_com_point_plan_task_project_adjust<br/>省重点项目调整表"]
        T4["ods_tdld_com_project_dispatch_impl_point<br/>省重点调度进展表"]
        T5["ods_tdld_dc_project<br/>赋码项目表"]
        T6["ods_tdld_com_major_plan_task_project<br/>省大中型项目表"]
        T7["ods_tdld_com_plan_task_project_funds<br/>项目资金表"]
        T8["ods_tdld_dictionary_items<br/>字典项表"]
        T9["ods_tdld_com_project_dispatch_impl_major<br/>调度主表"]
        T10["ods_tdld_dispatch_contact<br/>调度联系人表"]
        T11["ods_tdld_com_project_dispatch_impl_history_large<br/>省大中型调度历史进展表"]
        T12["ods_tdld_com_project_dispatch_impl_history_major<br/>历史调度主表"]
        T13["ods_tdld_com_dispatch_task_issued<br/>调度任务下发表"]
        T14["ods_tdld_com_dispatch_task_issued_project<br/>调度项目下发表"]
    end

    subgraph DS2["数据源：投资项目在线审批 (ods_tdld_)"]
        R1["ods_tdld_region_approve_item_info<br/>审批事项办理状态信息表"]
        R2["ods_tdld_region_apply_project_info<br/>项目申报基本信息表"]
        R3["ods_tdld_region_project_lerep_info<br/>项目单位信息表"]
        R4["ods_tdld_region_approval_process<br/>审批事项办理状态详细信息表"]
        R5["ods_tdld_region_approve_doc_info<br/>审批事项批复文件信息表"]
        R6["ods_tdld_region_approve_doc_att_info<br/>审批事项批复文件附件信息表"]
        R7["ods_tdld_region_approve_doc_material<br/>审批事项申请材料表"]
    end

    subgraph DS3["数据源：探查平台库"]
        P1["doc_structured_field_result<br/>文档结构化字段结果表"]
        P2["doc_template<br/>文档模板表"]
    end

    D1["dwd_tdld_szdxmxxkb<br/>省重点项目信息宽表"]
    D2["dwd_tdld_tzxmjysspxx<br/>投资项目建议书审批信息宽表"]
    D3["dwd_tdld_sdzxxmxxkb<br/>省大中型项目信息宽表"]
    D4["dwd_tdld_sdzxxmddxxkb<br/>省大中型项目调度信息宽表"]
    D5["ods_tdld_xmjyspfxx<br/>项目建议书批复信息表"]

    T2 --> D1
    T1 --> D1
    T3 --> D1
    T4 --> D1
    T5 --> D1

    R1 --> D2
    R2 --> D2
    R3 --> D2
    R4 --> D2
    R5 --> D2
    R6 --> D2
    R7 --> D2

    T6 --> D3
    T5 --> D3
    T7 --> D3
    T8 --> D3
    T9 --> D3
    T10 --> D3

    T6 --> D4
    T11 --> D4
    T12 --> D4
    T13 --> D4
    T14 --> D4
    T9 --> D4

    P1 --> D5
    P2 --> D5

    style D1 fill:#e8f4fc,stroke:#2563eb
    style D2 fill:#e8f4fc,stroke:#2563eb
    style D3 fill:#e8f4fc,stroke:#2563eb
    style D4 fill:#e8f4fc,stroke:#2563eb
    style D5 fill:#fef3c7,stroke:#d97706
```

---

## 3. 宽表一：`dwd_tdld_szdxmxxkb`（省重点项目信息宽表）

### 3.1 表级 ER 图（源表关联）

驱动表为**省重点项目最新记录**（`point_latest`），其余源表 LEFT JOIN；赋码表过滤 `SEQ_ID IS NOT NULL`。

```mermaid
erDiagram
    DWD_SZDXXMXXKB["dwd_tdld_szdxmxxkb<br/>省重点项目信息宽表"] {
    }

    ODS_POINT["ods_tdld_com_point_plan_task_project<br/>省重点项目表"] {
        string SOURCE_PROJECT_ID "储备项目ID"
        string PROJECT_CODE "项目代码"
    }

    ODS_RESERVE["ods_tdld_com_project_info<br/>储备项目信息表"] {
        string BASE_PROJECT_ID "基础项目ID"
        string PROJECT_CODE "项目代码"
    }

    ODS_ADJUST["ods_tdld_com_point_plan_task_project_adjust<br/>省重点项目调整表"] {
        string SOURCE_PROJECT_ID "储备项目ID"
    }

    ODS_DISPATCH["ods_tdld_com_project_dispatch_impl_point<br/>省重点调度进展表"] {
        string PROJECT_ID "储备项目ID"
    }

    ODS_DC["ods_tdld_dc_project<br/>赋码项目表"] {
        string PROJECT_CODE "项目代码"
        string SEQ_ID "赋码项目ID"
    }

    ODS_POINT ||--o{ DWD_SZDXXMXXKB : "产出"
    ODS_POINT }o--|| ODS_RESERVE : "SOURCE_PROJECT_ID = BASE_PROJECT_ID"
    ODS_POINT }o--o| ODS_ADJUST : "SOURCE_PROJECT_ID = SOURCE_PROJECT_ID"
    ODS_POINT }o--o| ODS_DISPATCH : "SOURCE_PROJECT_ID = PROJECT_ID"
    ODS_POINT }o--|| ODS_DC : "PROJECT_CODE = PROJECT_CODE"
```

### 3.2 加工血缘

```mermaid
flowchart LR
    A["ods_tdld_com_project_info<br/>储备项目信息表"] -->|按 PROJECT_CODE 取最新版本<br/>reserve_latest| D
    B["ods_tdld_com_point_plan_task_project<br/>省重点项目表"] -->|按 SOURCE_PROJECT_ID 取最新年份<br/>point_latest| D
    C["ods_tdld_com_point_plan_task_project_adjust<br/>省重点项目调整表"] -->|按 SOURCE_PROJECT_ID 取最新调整<br/>adjust_latest| D
    E["ods_tdld_com_project_dispatch_impl_point<br/>省重点调度进展表"] -->|按 PROJECT_ID 取最新调度<br/>dispatch_latest| D
    F["ods_tdld_dc_project<br/>赋码项目表"] --> D
    D["dwd_tdld_szdxmxxkb<br/>省重点项目信息宽表"]

    B -.->|LEFT JOIN| A
    B -.->|LEFT JOIN| C
    B -.->|LEFT JOIN| E
    B -.->|LEFT JOIN| F
    F -.->|WHERE SEQ_ID IS NOT NULL| D
```

**字段域映射（宽表列族）**

| 宽表字段域 | 来源表 |
|------------|--------|
| A. 赋码项目基础 | `ods_tdld_dc_project` |
| B. 储备项目 | `ods_tdld_com_project_info`（经 `reserve_latest`） |
| C. 省重点项目 | `ods_tdld_com_point_plan_task_project`（经 `point_latest`） |
| D. 省重点调整 | `ods_tdld_com_point_plan_task_project_adjust`（经 `adjust_latest`） |
| E. 省重点调度进展 | `ods_tdld_com_project_dispatch_impl_point`（经 `dispatch_latest`） |
| F. 元数据 | `CURRENT_TIMESTAMP` → `etl_time` |

---

## 4. 宽表二：`dwd_tdld_tzxmjysspxx`（投资项目建议书审批信息宽表）

### 4.1 表级 ER 图

以**审批事项**（过滤：事项名称含「政府投资项目建议书审批」且有效）为驱动，LEFT JOIN 项目、单位、流程、批复及材料聚合表。

```mermaid
erDiagram
    DWD_TZ["dwd_tdld_tzxmjysspxx<br/>投资项目建议书审批信息宽表"] {
    }

    ODS_ITEM["ods_tdld_region_approve_item_info<br/>审批事项办理状态信息表"] {
        string APPROVAL_ITEMID "审批事项ID"
        string PROJECT_CODE "项目代码"
        string RECEIVE_NUMBER "受理号"
    }

    ODS_PROJ["ods_tdld_region_apply_project_info<br/>项目申报基本信息表"] {
        string PROJECT_CODE "项目代码"
    }

    ODS_LEREP["ods_tdld_region_project_lerep_info<br/>项目单位信息表"] {
        string PROJECT_CODE "项目代码"
    }

    ODS_PROC["ods_tdld_region_approval_process<br/>审批事项办理状态详细信息表"] {
        string APPROVAL_ITEMID "审批事项ID"
    }

    ODS_DOC["ods_tdld_region_approve_doc_info<br/>审批事项批复文件信息表"] {
        string APPROVAL_ITEMID "审批事项ID"
        string APPROVAL_DOC_ID "批复文件ID"
    }

    ODS_ATT["ods_tdld_region_approve_doc_att_info<br/>审批事项批复文件附件信息表"] {
        string APPROVAL_DOC_ID "批复文件ID"
    }

    ODS_MAT["ods_tdld_region_approve_doc_material<br/>审批事项申请材料表"] {
        string APPLY_NUMBER "申请编号"
    }

    ODS_ITEM ||--o{ DWD_TZ : "产出"
    ODS_ITEM }o--o| ODS_PROJ : "PROJECT_CODE"
    ODS_ITEM }o--o| ODS_LEREP : "PROJECT_CODE"
    ODS_ITEM }o--o| ODS_PROC : "APPROVAL_ITEMID"
    ODS_ITEM }o--o| ODS_DOC : "APPROVAL_ITEMID"
    ODS_DOC ||--o{ ODS_ATT : "APPROVAL_DOC_ID"
    ODS_ITEM }o--o| ODS_MAT : "RECEIVE_NUMBER = APPLY_NUMBER"
```

### 4.2 加工血缘

```mermaid
flowchart TB
    I["ods_tdld_region_approve_item_info<br/>审批事项办理状态信息表"] -->|筛选建议书审批事项<br/>item_core| D["dwd_tdld_tzxmjysspxx<br/>投资项目建议书审批信息宽表"]

    P["ods_tdld_region_apply_project_info<br/>项目申报基本信息表"] -->|有效记录<br/>project_base| D
    L["ods_tdld_region_project_lerep_info<br/>项目单位信息表"] -->|按项目取最新单位<br/>lerep_base| D
    PR["ods_tdld_region_approval_process<br/>审批事项办理状态详细信息表"] -->|按事项取最新节点<br/>process_latest| D
    DOC["ods_tdld_region_approve_doc_info<br/>审批事项批复文件信息表"] -->|按事项聚合批复<br/>doc_agg| D
  DOC --> ATT["ods_tdld_region_approve_doc_att_info<br/>审批事项批复文件附件信息表"]
    ATT -->|桥接后聚合附件<br/>doc_att_agg| D
    MAT["ods_tdld_region_approve_doc_material<br/>审批事项申请材料表"] -->|按申请号聚合材料<br/>material_agg| D

    I -->|PROJECT_CODE| P
    I -->|PROJECT_CODE| L
    I -->|APPROVAL_ITEMID| PR
    I -->|APPROVAL_ITEMID| DOC
    I -->|APPROVAL_ITEMID| ATT
    I -->|RECEIVE_NUMBER = APPLY_NUMBER| MAT
```

---

## 5. 宽表三：`dwd_tdld_sdzxxmxxkb`（省大中型项目信息宽表）

### 5.1 表级 ER 图

主表为**省大中型项目表**（`t7`，过滤：2026 年、省级已报、审批类型非空且非 A00002/A00003）。

```mermaid
erDiagram
    DWD_SDZX["dwd_tdld_sdzxxmxxkb<br/>省大中型项目信息宽表"] {
    }

    ODS_MAJOR["ods_tdld_com_major_plan_task_project<br/>省大中型项目表"] {
        string ID "项目ID"
        string SOURCE_PROJECT_ID "储备库ID"
        string PROJECT_CODE "项目代码"
        string BELONG_YEAR "所属年份"
    }

    ODS_DC["ods_tdld_dc_project<br/>赋码项目表"] {
        string SEQ_ID "赋码项目ID"
        string PROJECT_CODE "项目代码"
    }

    ODS_FUNDS["ods_tdld_com_plan_task_project_funds<br/>项目资金表"] {
        string PROJECT_ID "项目ID"
    }

    ODS_DICT["ods_tdld_dictionary_items<br/>字典项表"] {
        string ITEM_KEY "字典键"
        string GROUP_NO "字典组"
    }

    ODS_DISP["ods_tdld_com_project_dispatch_impl_major<br/>调度主表"] {
        string PROJECT_ID "储备项目ID"
    }

    ODS_CONTACT["ods_tdld_dispatch_contact<br/>调度联系人表"] {
        string DC_PROJECT_ID "赋码项目ID"
    }

    ODS_MAJOR ||--o{ DWD_SDZX : "产出"
    ODS_MAJOR }o--o| ODS_DC : "SEQ_ID = SOURCE_PROJECT_ID"
    ODS_MAJOR }o--o| ODS_DC : "PROJECT_CODE（含铺底流资）"
    ODS_MAJOR }o--o| ODS_FUNDS : "ID = PROJECT_ID"
    ODS_MAJOR }o--o| ODS_DICT : "代码字段翻译"
    ODS_MAJOR }o--o| ODS_MAJOR : "同表：当年计划投资 t5"
    ODS_MAJOR }o--o| ODS_DISP : "SOURCE_PROJECT_ID = PROJECT_ID"
    ODS_MAJOR }o--o| ODS_CONTACT : "SOURCE_PROJECT_ID = DC_PROJECT_ID"
```

### 5.2 加工血缘

```mermaid
flowchart LR
    M["ods_tdld_com_major_plan_task_project<br/>省大中型项目表"] --> D["dwd_tdld_sdzxxmxxkb<br/>省大中型项目信息宽表"]

    DC["ods_tdld_dc_project<br/>赋码项目表"] -->|储备项目名/行业/状态| D
    DC -->|按项目代码取投资| D
    F["ods_tdld_com_plan_task_project_funds<br/>项目资金表"] -->|large 类型聚合<br/>funds| D
    DICT["ods_tdld_dictionary_items<br/>字典项表"] -->|多组 dict_g*| D
    M2["ods_tdld_com_major_plan_task_project<br/>省大中型项目表"] -->|同代码同年份计划投资<br/>t5| D
    DISP["ods_tdld_com_project_dispatch_impl_major<br/>调度主表"] -->|有实际开工记录| D
    CON["ods_tdld_dispatch_contact<br/>调度联系人表"] -->|dispatch_type=common| D
```

**字典组用途**

| CTE | 字典组 | 用途 |
|-----|--------|------|
| `dict_g1` | 1 | 地区、建设地点 |
| `dict_g7` | 7 | 建设性质 |
| `dict_g100017` | 100017 | 项目类别 |
| `dict_g100011` | 100011 | 登记注册类型 |
| `dict_g100012` | 100012 | 控股情况 |
| `dict_g1007` | 1007 | 行业 |
| `dict_g3` | 3 | 审批类型 |

---

## 6. 宽表四：`dwd_tdld_sdzxxmddxxkb`（省大中型项目调度信息宽表）

### 6.1 表级 ER 图

**往期**走历史调度链（LARGE → MAJOR → 任务下发）；**当前**走调度主表 + 项目下发表 + 任务下发表；最终按 `project_id + dispatch_period_no` 去重，**当前段优先**。

```mermaid
erDiagram
    DWD_DD["dwd_tdld_sdzxxmddxxkb<br/>省大中型项目调度信息宽表"] {
        string project_id "项目ID"
        string dispatch_period_no "调度期次号"
    }

    ODS_CP["ods_tdld_com_major_plan_task_project<br/>省大中型项目表"] {
        string ID "项目ID"
        string SOURCE_PROJECT_ID "储备库ID"
    }

    ODS_LARGE["ods_tdld_com_project_dispatch_impl_history_large<br/>省大中型调度历史进展表"] {
        string PROJECT_ID "项目ID"
        string SOURCE_ID "历史主表ID"
    }

    ODS_HMAJ["ods_tdld_com_project_dispatch_impl_history_major<br/>历史调度主表"] {
        string ID "记录ID"
        string TASK_ISSUED_ID "任务下发ID"
    }

    ODS_MAJ["ods_tdld_com_project_dispatch_impl_major<br/>调度主表"] {
        string PROJECT_ID "储备项目ID"
        string TASK_ISSUED_ID "任务下发ID"
    }

    ODS_IP["ods_tdld_com_dispatch_task_issued_project<br/>调度项目下发表"] {
        string SOURCE_ID "来源项目ID"
        string DISPATCH_TASK_ISSUED_ID "任务下发ID"
    }

    ODS_CDTI["ods_tdld_com_dispatch_task_issued<br/>调度任务下发表"] {
        string ID "任务下发ID"
        string TASK_NUMBER "期次号"
    }

    DWD_DD }o--|| ODS_CP : "主键 project_id"
    ODS_CP ||--o{ ODS_LARGE : "往期：ID = PROJECT_ID"
    ODS_LARGE }o--|| ODS_HMAJ : "SOURCE_ID = ID"
    ODS_HMAJ }o--o| ODS_CDTI : "TASK_ISSUED_ID = ID"
    ODS_CP ||--o{ ODS_MAJ : "当前：SOURCE_PROJECT_ID = PROJECT_ID"
    ODS_MAJ ||--o{ ODS_IP : "SOURCE_ID = PROJECT_ID"
    ODS_IP }o--|| ODS_CDTI : "DISPATCH_TASK_ISSUED_ID = ID"
```

### 6.2 加工血缘

```mermaid
flowchart TB
    subgraph hist["往期链路 history"]
        H1["ods_tdld_com_major_plan_task_project<br/>省大中型项目表"] --> H2["ods_tdld_com_project_dispatch_impl_history_large<br/>省大中型调度历史进展表"]
        H2 --> H3["ods_tdld_com_project_dispatch_impl_history_major<br/>历史调度主表"]
        H3 --> H4["ods_tdld_com_dispatch_task_issued<br/>调度任务下发表"]
        H1 & H2 & H3 & H4 --> HS["history_dispatch<br/>（段内去重 rn_seg=1）"]
    end

    subgraph cur["当前链路 current"]
        C1["ods_tdld_com_major_plan_task_project<br/>省大中型项目表"] --> C2["ods_tdld_com_project_dispatch_impl_major<br/>调度主表"]
        C2 --> C3["ods_tdld_com_dispatch_task_issued_project<br/>调度项目下发表"]
        C3 --> C4["ods_tdld_com_dispatch_task_issued<br/>调度任务下发表<br/>type=10 status=1"]
        C1 & C2 & C3 & C4 --> CS["current_dispatch<br/>（段内去重 rn_seg=1）"]
    end

    HS --> U["combined<br/>UNION ALL"]
    CS --> U
    U --> DED["deduped<br/>按 project_id+dispatch_period_no<br/>当前优先 rn_final=1"]
    IB["历史链投资率计算<br/>invest_base → invest"] --> DED
    DED --> OUT["dwd_tdld_sdzxxmddxxkb<br/>省大中型项目调度信息宽表"]
```

**关联要点（避免笛卡尔积）**

| 链路 | 关联键 | 备注 |
|------|--------|------|
| 往期任务 | `cdti.id = cpm.task_issued_id` | 禁止仅用 `task_number` |
| 当前任务 | `ip.dispatch_task_issued_id = cdti.id` | `cm.task_issued_id` 为空时走桥表 |
| 投资率 | `invest` LEFT JOIN 结果 | 往期段投资率在 `invest` CTE 补全 |

---

## 7. 宽表五：`ods_tdld_xmjyspfxx`（项目建议书批复信息表）

### 7.1 表级 ER 图

数据来自**探查平台库**（非发改 ODS），按文档模板筛选「项目建议书批复」，行转列宽表。

```mermaid
erDiagram
    ODS_XM["ods_tdld_xmjyspfxx<br/>项目建议书批复信息表"] {
        string file_id "文件ID"
    }

    ODS_FIELD["doc_structured_field_result<br/>文档结构化字段结果表"] {
        string file_id "文件ID"
        string field_code "字段编码"
        string template_id "模板ID"
    }

    ODS_TPL["doc_template<br/>文档模板表"] {
        string template_id "模板ID"
        string template_code "模板编码"
    }

    ODS_FIELD }o--|| ODS_TPL : "template_id"
    ODS_FIELD ||--o{ ODS_XM : "按 file_id 行转列聚合"
```

### 7.2 加工血缘

```mermaid
flowchart LR
    R["doc_structured_field_result<br/>文档结构化字段结果表"] --> B["base<br/>筛选项目建议书批复模板"]
    T["doc_template<br/>文档模板表"] --> B
    B --> FM["file_meta<br/>按 file_id 取最新解析/复核"]
    FM --> X["ods_tdld_xmjyspfxx<br/>项目建议书批复信息表"]
    B -->|MAX CASE 行转列| X
```

---

## 8. 跨宽表逻辑关联（业务视角）

以下为**非 SQL 直接 JOIN**，供投贷联动分析串联使用：

```mermaid
flowchart LR
    D1["dwd_tdld_szdxmxxkb<br/>省重点项目信息宽表"]
    D3["dwd_tdld_sdzxxmxxkb<br/>省大中型项目信息宽表"]
    D4["dwd_tdld_sdzxxmddxxkb<br/>省大中型项目调度信息宽表"]
    D2["dwd_tdld_tzxmjysspxx<br/>投资项目建议书审批信息宽表"]
    D5["ods_tdld_xmjyspfxx<br/>项目建议书批复信息表"]

    DC["ods_tdld_dc_project<br/>赋码项目表"]

    D1 -->|project_code| DC
    D3 -->|project_code / source_project_id| DC
    D2 -->|project_code| DC
    D5 -.->|project_code 解析字段| DC
    D3 -->|project_id| D4
```

| 关联键 | 可关联宽表 |
|--------|------------|
| `project_code` / `项目代码` | 省重点、省大中型、建议书审批、建议书批复（解析） |
| `project_id`（大中型库内 ID） | 省大中型信息宽表 ↔ 省大中型调度宽表 |
| `source_project_id` / 储备 ID | 省重点、省大中型与赋码表 `seq_id` |

---

## 9. 源表中文名速查

| 物理表名 | 中文名称 | 使用宽表 |
|----------|----------|----------|
| `ods_tdld_com_project_info` | 储备项目信息表 | 省重点 |
| `ods_tdld_com_point_plan_task_project` | 省重点项目表 | 省重点 |
| `ods_tdld_com_point_plan_task_project_adjust` | 省重点项目调整表 | 省重点 |
| `ods_tdld_com_project_dispatch_impl_point` | 省重点调度进展表 | 省重点 |
| `ods_tdld_dc_project` | 赋码项目表 | 省重点、省大中型 |
| `ods_tdld_region_approve_item_info` | 审批事项办理状态信息表 | 建议书审批 |
| `ods_tdld_region_apply_project_info` | 项目申报基本信息表 | 建议书审批 |
| `ods_tdld_region_project_lerep_info` | 项目单位信息表 | 建议书审批 |
| `ods_tdld_region_approval_process` | 审批事项办理状态详细信息表 | 建议书审批 |
| `ods_tdld_region_approve_doc_info` | 审批事项批复文件信息表 | 建议书审批 |
| `ods_tdld_region_approve_doc_att_info` | 审批事项批复文件附件信息表 | 建议书审批 |
| `ods_tdld_region_approve_doc_material` | 审批事项申请材料表 | 建议书审批 |
| `ods_tdld_com_major_plan_task_project` | 省大中型项目表 | 省大中型信息、调度 |
| `ods_tdld_com_plan_task_project_funds` | 项目资金表 | 省大中型信息 |
| `ods_tdld_dictionary_items` | 字典项表 | 省大中型信息 |
| `ods_tdld_com_project_dispatch_impl_major` | 调度主表 | 省大中型信息、调度 |
| `ods_tdld_dispatch_contact` | 调度联系人表 | 省大中型信息 |
| `ods_tdld_com_project_dispatch_impl_history_large` | 省大中型调度历史进展表 | 省大中型调度 |
| `ods_tdld_com_project_dispatch_impl_history_major` | 历史调度主表 | 省大中型调度 |
| `ods_tdld_com_dispatch_task_issued` | 调度任务下发表 | 省大中型调度 |
| `ods_tdld_com_dispatch_task_issued_project` | 调度项目下发表 | 省大中型调度 |
| `doc_structured_field_result` | 文档结构化字段结果表 | 建议书批复 |
| `doc_template` | 文档模板表 | 建议书批复 |

---

## 10. 使用说明

1. **渲染 Mermaid**：在 VS Code（Mermaid 插件）、Cursor 预览或 [mermaid.live](https://mermaid.live) 中打开本文件即可查看图形。  
2. **ER 与血缘分工**：ER 图表达**表间 JOIN 关系**；血缘图表达**加工顺序与去重/聚合规则**。  
3. **命名约定**：结果表以 `dwd_tdld_` / `ods_tdld_` 为逻辑数据集名；源表均带 `ods_tdld_` 前缀（探查平台两表除外）。

*文档生成时间：依据 `99_BACKUP/投贷联动数据集-加工规则.sql` 静态解析。*
