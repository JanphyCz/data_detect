# DWD 字段元数据审计 — 项目调度模型

> 数据源 `DS-20260403-B4160994` · 审计日期：2026-06-03

## 1. 颗粒度

| DWD 表 | 颗粒度键 | 加工去重 |
|--------|----------|----------|
| `dwd_xmqsmzq_zdxmddxxkb` | `project_id` + `dispatch_period_no` | `rn_final=1`，当前优先 |
| `dwd_xmqsmzq_dzxxmddxxkb` | 同上 | 同 sql-3 |

§3 校验 SQL 见加工规则文件尾部。

## 2. 核心键来源

| 字段 | 重大项目来源 | 大中型来源 | 探查完整率参考 |
|------|--------------|--------------|----------------|
| `project_id` | `COM_POINT_PLAN_TASK_PROJECT.ID` 100% | `COM_MAJOR_PLAN_TASK_PROJECT.ID` 100% | 逻辑主键 |
| `source_project_id` | 计划表 `SOURCE_PROJECT_ID` ~57% | 计划表 ~60% | 对接储备/赋码 |
| `dispatch_period_no` | `HISTORY_POINT.TASK_NUMBER` / 任务表 | `HISTORY_MAJOR.TASK_NUMBER` / 任务表 | 标准码 YYYYMM |

## 3. 无效引用检查

| 检查项 | 结果 |
|--------|------|
| ODS 表名均在 §1 清单内 | 通过（9 张） |
| DWD 仅引用已贴源 ODS + 码表 | 通过 |
| JOIN 任务表使用 `ID` 非 `TASK_NUMBER` | 通过 |

## 4. 码表翻译

| 字段 | `field_name`（映射表） | 备注 |
|------|------------------------|------|
| `dispatch_task_status_desc` | `status` | 依赖 standard_code 是否收录调度任务状态 |
| `fill_info_desc` | `fill_info` | 首版 JOIN，无匹配时 desc 为空 |
| `approve_status_desc` | `approve_status` | 同上 |

缺口：调度专域码值需后续在 `standard_code_info` 补录后重跑 §1.5。

## 5. 待实库补验

- `HISTORY_LARGE.SOURCE_ID` 与 `HISTORY_MAJOR.ID` 交集率（见 `proj_dispatch_model/docs/dispatch_er_diagram_verified.md` §五）
