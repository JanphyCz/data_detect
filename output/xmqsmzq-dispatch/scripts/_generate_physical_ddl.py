# -*- coding: utf-8 -*-
"""Generate ODS+DWD DDL with column comments and PK from probe metadata (data_detect)."""
import json
from pathlib import Path
from typing import Optional

import psycopg2

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1] / "项目全生命周期-项目调度模型-物理模型DDL.sql"
SOURCE_ID = "DS-20260403-B4160994"

ODS_TABLES = [
    ("COM_POINT_PLAN_TASK_PROJECT", "ods_xmqsmzq_com_point_plan_task_project", "省重点项目表（重大项目-计划）"),
    ("COM_PROJECT_DISPATCH_IMPL_POINT", "ods_xmqsmzq_com_project_dispatch_impl_point", "省重点调度进展表（重大项目-当前）"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "ods_xmqsmzq_com_project_dispatch_impl_history_point", "省重点调度历史进展表（重大项目-历史）"),
    ("COM_MAJOR_PLAN_TASK_PROJECT", "ods_xmqsmzq_com_major_plan_task_project", "省大中型项目表（大中型-计划）"),
    ("COM_PROJECT_DISPATCH_IMPL_MAJOR", "ods_xmqsmzq_com_project_dispatch_impl_major", "调度主表（大中型-当前）"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE", "ods_xmqsmzq_com_project_dispatch_impl_history_large", "省大中型调度历史进展表（大中型-历史桥）"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR", "ods_xmqsmzq_com_project_dispatch_impl_history_major", "历史调度主表（大中型-历史明细）"),
    ("COM_DISPATCH_TASK_ISSUED", "ods_xmqsmzq_com_dispatch_task_issued", "调度任务下发表（共用）"),
    ("COM_DISPATCH_TASK_ISSUED_PROJECT", "ods_xmqsmzq_com_dispatch_task_issued_project", "调度项目下发表（共用桥表）"),
]

BID_CODE_DDL = PROJECT_ROOT / "output" / "AI_ASK" / "ddl" / "ods_xmqsmzq_code_field_mapping.sql"

DWD_TABLES = [
    (
        "dwd_xmqsmzq_zdxmddxxkb",
        "重大项目（省重点）项目调度信息宽表；当前+历史合并，每期一条",
        "重大项目",
        "省重点计划表 ID（COM_POINT_PLAN_TASK_PROJECT.ID）",
    ),
    (
        "dwd_xmqsmzq_dzxxmddxxkb",
        "大中型项目调度信息宽表；当前+历史合并，每期一条",
        "大中型项目",
        "省大中型计划表 ID（COM_MAJOR_PLAN_TASK_PROJECT.ID）",
    ),
]

DWD_COLUMN_COMMENTS = {
    "project_id": "项目主键（计划表 ID）",
    "dispatch_period_no": "调度期次号（源字段 TASK_NUMBER，格式 YYYYMM）",
    "project_name": "项目名称",
    "source_project_id": "储备库项目 ID，对接全生命周期/赋码",
    "project_code": "项目代码，对接审批/赋码域",
    "image_progress": "形象进度（重大：年度建设内容；大中型：形象进度描述）",
    "issues_and_suggestions": "存在问题及建议",
    "last_period_completed_funds_wan": "上一期已完成投资（万元）",
    "current_period_completed_investment_wan": "本期已完成投资（万元）",
    "last_period_year_completion_rate": "上一期年度投资完成率",
    "current_period_year_completion_rate": "本期年度投资完成率",
    "dispatch_record_id": "调度记录主键（当前/历史调度表 ID）",
    "dispatch_project_id": "调度表项目关联键（源 PROJECT_ID）",
    "dispatch_task_issued_id": "调度任务下发记录 ID",
    "task_issued_id": "调度任务下发表 ID（COM_DISPATCH_TASK_ISSUED.ID）",
    "dispatch_date": "调度日期",
    "dispatch_start_time": "调度任务开始时间",
    "dispatch_end_time": "调度任务结束时间",
    "dispatch_task_status": "调度任务状态代码",
    "dispatch_task_status_desc": "调度任务状态中文（码表翻译）",
    "fill_info": "填报状态代码",
    "fill_info_desc": "填报状态中文（码表翻译）",
    "approve_status": "审核状态代码",
    "approve_status_desc": "审核状态中文（码表翻译）",
    "data_segment": "数据段标识：current=当前调度，history=历史调度",
    "project_category": "项目类别（重大项目/大中型项目）",
    "etl_time": "DWD 加工写入时间",
}

# 逻辑主键探查噪声字段（非行级主键）
LOGICAL_PK_EXCLUDE = frozenset(
    {
        "CREATE_TIME",
        "UPDATE_TIME",
        "VERSION",
        "CREATE_USER_ID",
        "UPDATE_USER_ID",
    }
)

DWD_DDL_COLUMNS = [
    ("project_id", "VARCHAR(64) NOT NULL"),
    ("dispatch_period_no", "VARCHAR(38) NOT NULL"),
    ("project_name", "VARCHAR(500)"),
    ("source_project_id", "VARCHAR(64)"),
    ("project_code", "VARCHAR(100)"),
    ("image_progress", "TEXT"),
    ("issues_and_suggestions", "TEXT"),
    ("last_period_completed_funds_wan", "NUMERIC(20, 4)"),
    ("current_period_completed_investment_wan", "NUMERIC(20, 4)"),
    ("last_period_year_completion_rate", "VARCHAR(32)"),
    ("current_period_year_completion_rate", "VARCHAR(32)"),
    ("dispatch_record_id", "VARCHAR(64)"),
    ("dispatch_project_id", "VARCHAR(64)"),
    ("dispatch_task_issued_id", "VARCHAR(64)"),
    ("task_issued_id", "VARCHAR(64)"),
    ("dispatch_date", "TIMESTAMP"),
    ("dispatch_start_time", "TIMESTAMP"),
    ("dispatch_end_time", "TIMESTAMP"),
    ("dispatch_task_status", "VARCHAR(20)"),
    ("dispatch_task_status_desc", "TEXT"),
    ("fill_info", "VARCHAR(20)"),
    ("fill_info_desc", "TEXT"),
    ("approve_status", "VARCHAR(20)"),
    ("approve_status_desc", "TEXT"),
    ("data_segment", "VARCHAR(16)"),
    ("project_category", "VARCHAR(32) NOT NULL DEFAULT '{category}'"),
    ("etl_time", "TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP"),
]


def load_db():
    cfg = dict(host="127.0.0.1", port=5432, dbname="data_detect", user="postgres", password="postgres")
    env = PROJECT_ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k == "DB_URL":
                cfg["host"] = v
            elif k == "DB_PORT":
                cfg["port"] = int(v)
            elif k == "DB_PASSWORD":
                cfg["password"] = v
            elif k == "DB_ACCOUNT":
                cfg["user"] = v
            elif k == "DB_NAME":
                cfg["dbname"] = v
    return cfg


def pg_type(data_type: str) -> str:
    return (data_type or "TEXT").strip() or "TEXT"


def sql_literal(text: str) -> str:
    return (text or "").strip().replace("'", "''")


def resolve_column_comment(field_name: str, field_name_cn: Optional[str], description: Optional[str]) -> str:
    cn = (field_name_cn or "").strip()
    desc = (description or "").strip()
    if cn and desc and desc != cn:
        return f"{cn}；{desc}"
    if cn:
        return cn
    if desc:
        return desc
    return field_name


_CN_FALLBACK_CACHE: dict[str, tuple[Optional[str], Optional[str]]] = {}


def fetch_field_cn_fallback(cur, field_name: str) -> tuple[Optional[str], Optional[str]]:
    key = field_name.upper()
    if key in _CN_FALLBACK_CACHE:
        return _CN_FALLBACK_CACHE[key]
    cur.execute(
        """
        SELECT df.field_name_cn, df.description
        FROM datasource_fields df
        JOIN datasource_tables dt ON dt.table_id = df.table_id
        WHERE dt.source_id = %s
          AND upper(df.field_name) = upper(%s)
          AND nullif(trim(coalesce(df.field_name_cn, '')), '') IS NOT NULL
        ORDER BY dt.row_count DESC NULLS LAST
        LIMIT 1
        """,
        (SOURCE_ID, field_name),
    )
    row = cur.fetchone()
    result = (row[0], row[1]) if row else (None, None)
    _CN_FALLBACK_CACHE[key] = result
    return result


def fetch_columns(cur, source_table: str):
    cur.execute(
        """
        SELECT df.field_name,
               df.data_type,
               COALESCE(df.is_primary_key, false),
               df.field_name_cn,
               df.description
        FROM datasource_fields df
        JOIN datasource_tables dt ON dt.table_id = df.table_id
        WHERE dt.source_id = %s AND upper(dt.table_name) = upper(%s)
        ORDER BY df.position NULLS LAST, df.field_name
        """,
        (SOURCE_ID, source_table),
    )
    rows = []
    for name, dtype, pk, cn, desc in cur.fetchall():
        if not (cn or "").strip() and not (desc or "").strip():
            fb_cn, fb_desc = fetch_field_cn_fallback(cur, name)
            cn = cn or fb_cn
            desc = desc or fb_desc
        rows.append((name, dtype, pk, cn, desc))
    return rows


def parse_json_name_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x or "").strip()]
    text = str(value).strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x or "").strip()]
    except json.JSONDecodeError:
        pass
    return []


def fetch_table_level_pks(cur, source_table: str) -> tuple[list[str], list[str]]:
    cur.execute(
        """
        SELECT tlp.physical_primary_keys, tlp.logical_primary_keys
        FROM table_level_probe_results tlp
        JOIN datasource_tables dt ON dt.table_id = tlp.table_id
        WHERE dt.source_id = %s AND upper(dt.table_name) = upper(%s)
        ORDER BY tlp.aggregated_at DESC NULLS LAST
        LIMIT 1
        """,
        (SOURCE_ID, source_table),
    )
    row = cur.fetchone()
    if not row:
        return [], []
    return parse_json_name_list(row[0]), parse_json_name_list(row[1])


def fetch_code_physical_pk(cur, source_table: str) -> list[str]:
    cur.execute(
        """
        SELECT DISTINCT upper(cr.field_name) AS field_name
        FROM code_field_probe_results cr
        WHERE upper(cr.table_name) = upper(%s)
          AND upper(cr.result_sub_type) = 'PHYSICAL_PRIMARY_KEY_FIELD'
        ORDER BY 1
        """,
        (source_table,),
    )
    return [str(r[0]).lower() for r in cur.fetchall() if r[0]]


def resolve_ods_primary_key(
    cur, source_table: str, columns: list
) -> tuple[list[str], str]:
    """Return (pk_column_names_lower, evidence_source_label)."""
    col_set = {name.lower() for name, *_ in columns}

    df_pk = sorted({name.lower() for name, _, is_pk, _, _ in columns if is_pk and name.lower() in col_set})
    if df_pk:
        return df_pk, "datasource_fields.is_primary_key"

    physical, logical = fetch_table_level_pks(cur, source_table)
    phys_pk = sorted({x.lower() for x in physical if x.lower() in col_set})
    if phys_pk:
        return phys_pk, "table_level_probe_results.physical_primary_keys"

    code_phys = sorted({x for x in fetch_code_physical_pk(cur, source_table) if x in col_set})
    if code_phys:
        return code_phys, "code_field_probe_results.PHYSICAL_PRIMARY_KEY_FIELD"

    logical_avail = [
        x.lower()
        for x in logical
        if x.upper() not in LOGICAL_PK_EXCLUDE and x.lower() in col_set
    ]
    if "id" in logical_avail:
        return ["id"], "table_level_probe_results.logical_primary_keys（ID）"
    if len(logical_avail) == 1:
        return logical_avail, "table_level_probe_results.logical_primary_keys"
    if len(logical_avail) > 1:
        ordered = sorted(logical_avail, key=lambda c: (0 if c == "id" else 1, c))
        return ordered, "table_level_probe_results.logical_primary_keys（组合）"

    if "id" in col_set:
        return ["id"], "推断（源表含 ID 列，探查未登记物理主键）"
    return [], "未解析到主键"


def emit_column_comments(schema: str, table: str, comments: list[tuple[str, str]]) -> list[str]:
    lines = []
    for col, text in comments:
        if not text:
            continue
        lines.append(
            f"COMMENT ON COLUMN {schema}.{table}.{col} IS '{sql_literal(text)}';"
        )
    return lines


def render_ods_table(
    cur,
    source_table: str,
    schema: str,
    ods_name: str,
    table_comment: str,
    columns,
) -> str:
    pk_cols, pk_evidence = resolve_ods_primary_key(cur, source_table, columns)
    pk_set = set(pk_cols)
    lines = [
        f"-- ODS 主键来源：{pk_evidence}" + (f" → ({', '.join(pk_cols)})" if pk_cols else ""),
        f"DROP TABLE IF EXISTS {schema}.{ods_name};",
        f"CREATE TABLE IF NOT EXISTS {schema}.{ods_name} (",
    ]
    col_defs = []
    col_comments = []
    missing_cn = []
    for name, dtype, _pk, field_name_cn, description in columns:
        col = name.lower()
        ddl_type = pg_type(dtype)
        if col in pk_set:
            ddl_type = f"{ddl_type} NOT NULL"
        col_defs.append(f"    {col} {ddl_type}")
        comment = resolve_column_comment(name, field_name_cn, description)
        if not (field_name_cn or "").strip() and not (description or "").strip():
            missing_cn.append(col)
        col_comments.append((col, comment))
    col_defs.append("    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP")
    col_comments.append(("etl_time", "贴源加载时间"))
    if pk_cols:
        col_defs.append(f"    PRIMARY KEY ({', '.join(pk_cols)})")
    lines.append(",\n".join(col_defs))
    lines.append(");")
    lines.append(f"COMMENT ON TABLE {schema}.{ods_name} IS '{sql_literal(table_comment)}；贴源+etl_time';")
    lines.extend(emit_column_comments(schema, ods_name, col_comments))
    if missing_cn:
        lines.append(f"-- WARN: 以下列探查库无中文名，已用英文名占位：{', '.join(missing_cn[:8])}"
                      + ("..." if len(missing_cn) > 8 else ""))
    return "\n".join(lines)


def render_dwd_table(table_name: str, table_comment: str, category: str, project_id_comment: str) -> str:
    schema = "dwd"
    lines = [
        f"-- {table_name} — {category}调度信息宽表",
        f"DROP TABLE IF EXISTS {schema}.{table_name};",
        f"CREATE TABLE IF NOT EXISTS {schema}.{table_name} (",
    ]
    col_defs = []
    col_comments = []
    for col, ddl in DWD_DDL_COLUMNS:
        ddl_line = ddl.format(category=category)
        col_defs.append(f"    {col:<40} {ddl_line}")
        text = DWD_COLUMN_COMMENTS.get(col, col)
        if col == "project_id":
            text = project_id_comment
        if col == "project_category":
            text = f"项目类别（固定值：{category}）"
        col_comments.append((col, text))
    col_defs.append("    PRIMARY KEY (project_id, dispatch_period_no)")
    lines.append(",\n".join(col_defs))
    lines.append(");")
    lines.append(f"COMMENT ON TABLE {schema}.{table_name} IS '{sql_literal(table_comment)}';")
    lines.extend(emit_column_comments(schema, table_name, col_comments))
    idx = "zdxmdd" if "zdxm" in table_name else "dzxxmdd"
    lines.append(
        f"CREATE INDEX IF NOT EXISTS idx_dwd_xmqsmzq_{idx}_source\n"
        f"    ON {schema}.{table_name} (source_project_id);"
    )
    return "\n".join(lines)


def load_code_mapping_section() -> str:
    text = BID_CODE_DDL.read_text(encoding="utf-8")
    text = text.replace(
        "CREATE TABLE IF NOT EXISTS ods_xmqsmzq_code_field_mapping",
        "CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_code_field_mapping",
    )
    text = text.replace(
        "COMMENT ON TABLE ods_xmqsmzq_code_field_mapping",
        "COMMENT ON TABLE ods.ods_xmqsmzq_code_field_mapping",
    )
    text = text.replace(
        "COMMENT ON COLUMN ods_xmqsmzq_code_field_mapping",
        "COMMENT ON COLUMN ods.ods_xmqsmzq_code_field_mapping",
    )
    text = text.replace("ON ods_xmqsmzq_code_field_mapping", "ON ods.ods_xmqsmzq_code_field_mapping")
    text = text.replace("ALTER TABLE ods_xmqsmzq_code_field_mapping", "ALTER TABLE ods.ods_xmqsmzq_code_field_mapping")
    if "DROP TABLE IF EXISTS ods.ods_xmqsmzq_code_field_mapping" not in text:
        text = "DROP TABLE IF EXISTS ods.ods_xmqsmzq_code_field_mapping;\n" + text
    return text.strip()


def main():
    conn = psycopg2.connect(**load_db())
    cur = conn.cursor()
    parts = [
        "-- =============================================================================",
        "-- 项目全生命周期-项目调度模型 — ODS + DWD 物理模型 DDL",
        "-- 颗粒度（DWD）：project_id + dispatch_period_no",
        "-- 设计：output/xmqsmzq-dispatch/项目全生命周期-项目调度模型-物理模型设计.md",
        "-- ODS 列类型/中文注释/主键：datasource_fields + table_level_probe_results（DS-20260403-B4160994）",
        "-- =============================================================================",
        "",
        "CREATE SCHEMA IF NOT EXISTS ods;",
        "CREATE SCHEMA IF NOT EXISTS dwd;",
        "",
        "-- =============================================================================",
        "-- 第一部分 — ODS 码表（与招投中标域共用）",
        "-- =============================================================================",
        load_code_mapping_section(),
        "",
        "-- =============================================================================",
        "-- 第二部分 — ODS 贴源（9 张，结构≈源表 + etl_time）",
        "-- =============================================================================",
    ]
    total_cols = 0
    commented_cols = 0
    for src, ods, cn in ODS_TABLES:
        cols = fetch_columns(cur, src)
        if not cols:
            raise RuntimeError(f"No columns for {src}")
        total_cols += len(cols) + 1
        for row in cols:
            if (row[3] or "").strip() or (row[4] or "").strip():
                commented_cols += 1
        commented_cols += 1  # etl_time
        parts.append("")
        parts.append(f"-- {cn}")
        parts.append(render_ods_table(cur, src, "ods", ods, cn, cols))
    conn.close()

    parts.extend(
        [
            "",
            "-- =============================================================================",
            "-- 第三部分 — DWD 宽表（2 张）",
            "-- =============================================================================",
            "",
        ]
    )
    for table_name, table_comment, category, pk_comment in DWD_TABLES:
        parts.append(render_dwd_table(table_name, table_comment, category, pk_comment))
        parts.append("")
        total_cols += len(DWD_DDL_COLUMNS)
        commented_cols += len(DWD_DDL_COLUMNS)

    parts.append(
        f"-- 字段中文注释覆盖：ODS+DWD 共 {commented_cols} 列（生成时统计）"
    )
    OUT.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes, comments {commented_cols}/{total_cols})")


if __name__ == "__main__":
    main()
