# 项目调度模型（proj_dispatch_model）

数据源：**发改-重大项目调度管理系统库**（`DS-20260403-B4160994`）

本目录集中存放「项目调度」相关的探查脚本、ER 文档与探查导出数据。**后续所有同类产出均放在此目录下，并按功能子目录归档。**

**SRC→ODS→DWD 正式交付**（`ods_xmqsmzq_` / `dwd_xmqsmzq_`）见：`output/xmqsmzq-dispatch/`（项目全生命周期-项目调度模型）。

## 目录结构

| 子目录 | 用途 | 当前文件 |
|--------|------|----------|
| `scripts/probe/` | 从探查后端库 `data_detect` 拉取元数据/质量/代码探查结果 | `export_dispatch_er_probe.py`、`.mjs`，`query_dispatch_tables.py`，`query_point_dispatch.py` |
| `scripts/_paths.py` | 路径常量（模型根目录、项目根目录、各产物路径） | 供 probe 脚本引用 |
| `sql/` | 探查验证用加工 SQL（投贷联动前缀 `ods_tdld_`） | `sql-3_dispatch_refactored.sql`；生产 ETL 见 `output/xmqsmzq-dispatch/` |
| `docs/` | ER 图、关联验证说明 | `dispatch_er_diagram_verified.md` |
| `data/` | 探查导出 JSON（可再生成） | `dispatch_er_probe_export.json`，`point_dispatch_probe.json` |

## 常用命令

在仓库根目录执行：

```bash
# 大中型 sql-3 六表 ER 探查导出
python output/proj_dispatch_model/scripts/probe/export_dispatch_er_probe.py

# 列出台账内调度相关表 + 关键字段唯一率
python output/proj_dispatch_model/scripts/probe/query_dispatch_tables.py

# 省重点 / 大中型进展表字段探查导出
python output/proj_dispatch_model/scripts/probe/query_point_dispatch.py
```

数据库连接读取项目根目录 `.env`（`DB_URL`、`DB_PORT`、`DB_NAME` 等）。

## 归档规则（后续遵循）

1. **禁止**在 `scripts/` 根目录或 `output/` 根目录新增调度模型零散文件。
2. 新脚本 → `scripts/probe/`（或按需新增 `scripts/etl/` 等同级功能目录）。
3. 新 SQL → `sql/`；新说明文档 → `docs/`；探查/中间 JSON → `data/`。
4. 脚本内路径统一通过 `scripts/_paths.py` 引用，避免硬编码旧路径。
