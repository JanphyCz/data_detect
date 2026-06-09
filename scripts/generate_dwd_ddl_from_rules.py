import re
from pathlib import Path
from typing import NamedTuple

import psycopg2


ROOT = Path(__file__).resolve().parents[1]
RULE_SQL = ROOT / "output" / "AI_ASK" / "项目全生命周期-招投中标模型-加工规则.sql"
OUT_DDL = ROOT / "output" / "AI_ASK" / "项目全生命周期-招投中标模型-DWD物理模型DDL.sql"
TYPE_AUDIT_MD = ROOT / "output" / "AI_ASK" / "config" / "dwd_ddl_type_audit.md"

SOURCE_ID = "DS-20260413-0C11638D"

ODS_TO_CG = {
    "ods_xmqsmzq_cg_biaoduaninfo": "cg_biaoduaninfo",
    "ods_xmqsmzq_cg_projectinfo": "cg_projectinfo",
    "ods_xmqsmzq_cg_chubufabao": "cg_chubufabao",
    "ods_xmqsmzq_cg_zbggandbd": "cg_zbggandbd",
    "ods_xmqsmzq_cg_zbfileandbd": "cg_zbfileandbd",
    "ods_xmqsmzq_cg_zhaobiaogginfo": "cg_zhaobiaogginfo",
    "ods_xmqsmzq_cg_zhaobiaofilebeian": "cg_zhaobiaofilebeian",
    "ods_xmqsmzq_cg_chengqing": "cg_chengqing",
    "ods_xmqsmzq_cg_toubiaodanwei": "cg_toubiaodanwei",
    "ods_xmqsmzq_cg_tbbm_danwei_multi": "cg_tbbm_danwei_multi",
    "ods_xmqsmzq_cg_kaipingbiaoresult": "cg_kaipingbiaoresult",
    "ods_xmqsmzq_cg_pwbeianandbd": "cg_pwbeianandbd",
    "ods_xmqsmzq_cg_pingweibeian": "cg_pingweibeian",
    "ods_xmqsmzq_cg_zhongbiaodetail": "cg_zhongbiaodetail",
    "ods_xmqsmzq_cg_zhongbiaogs": "cg_zhongbiaogs",
    "ods_xmqsmzq_cg_zhongbiaotzs": "cg_zhongbiaotzs",
    "ods_xmqsmzq_cg_zhongbiaojieguo": "cg_zhongbiaojieguo",
    "ods_xmqsmzq_cg_tzszhongbiaodetail": "cg_tzszhongbiaodetail",
    "ods_xmqsmzq_code_field_mapping": "ods_xmqsmzq_code_field_mapping",
}

MARKERS = [
    ("DWD-1：dwd_xmqsmzq_xmbdjbxxb", "dwd_xmqsmzq_xmbdjbxxb"),
    ("DWD-2：dwd_xmqsmzq_zbggwjxxkb", "dwd_xmqsmzq_zbggwjxxkb"),
    ("DWD-3：dwd_xmqsmzq_tbxxkb", "dwd_xmqsmzq_tbxxkb"),
    ("DWD-4：dwd_xmqsmzq_kpbjgxxkb", "dwd_xmqsmzq_kpbjgxxkb"),
    ("DWD-5：dwd_xmqsmzq_zbgsmxkb", "dwd_xmqsmzq_zbgsmxkb"),
    ("DWD-6：dwd_xmqsmzq_zbtzsjgkb", "dwd_xmqsmzq_zbtzsjgkb"),
]

PK_HINTS = {
    "dwd_xmqsmzq_xmbdjbxxb": "biaoduanguid",
    "dwd_xmqsmzq_zbggwjxxkb": "biaoduanguid",
    "dwd_xmqsmzq_tbxxkb": "biaoduanguid, danweiguid",
    "dwd_xmqsmzq_kpbjgxxkb": "biaoduanguid",
    "dwd_xmqsmzq_zbgsmxkb": "biaoduanguid",
    "dwd_xmqsmzq_zbtzsjgkb": "biaoduanguid, danweiguid",
}

TABLE_COMMENTS = {
    "dwd_xmqsmzq_xmbdjbxxb": "项目标段基本信息宽表",
    "dwd_xmqsmzq_zbggwjxxkb": "招标公告文件宽表",
    "dwd_xmqsmzq_tbxxkb": "投标报名宽表",
    "dwd_xmqsmzq_kpbjgxxkb": "开评标结果宽表",
    "dwd_xmqsmzq_zbgsmxkb": "中标公示明细宽表",
    "dwd_xmqsmzq_zbtzsjgkb": "中标通知书结果宽表",
}

SQL_KEYWORDS = {
    "SELECT", "FROM", "WHERE", "AND", "OR", "CASE", "WHEN", "THEN", "ELSE", "END",
    "NULLIF", "TRIM", "COALESCE", "STRING_AGG", "COUNT", "MAX", "CURRENT_TIMESTAMP",
    "DISTINCT", "ORDER", "BY", "AS", "ON", "LEFT", "JOIN", "INNER", "NOT", "LIKE",
    "PARTITION", "OVER", "ROW_NUMBER", "DESC", "NULLS", "LAST", "TRUE", "FALSE",
}


class SelectItem(NamedTuple):
    expression: str
    alias: str
    comment: str


class TypeInference(NamedTuple):
    pg_type: str
    source: str  # datasource | ods_pg | expr | fallback


def load_db_cfg() -> dict:
    cfg = {
        "host": "127.0.0.1",
        "port": 5432,
        "user": "postgres",
        "password": "postgres",
        "dbname": "data_detect",
    }
    env_path = ROOT / ".env"
    if not env_path.exists():
        return cfg
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if k == "DB_URL":
            cfg["host"] = v
        elif k == "DB_PORT":
            cfg["port"] = int(v)
        elif k == "DB_ACCOUNT":
            cfg["user"] = v
        elif k == "DB_PASSWORD":
            cfg["password"] = v
        elif k == "DB_NAME":
            cfg["dbname"] = v
    return cfg


def map_datasource_type_to_pg(data_type: str) -> str:
    t = (data_type or "").strip().upper()
    if not t:
        return "text"
    if t == "TIMESTAMP":
        return "timestamp without time zone"
    if t == "DATE":
        return "date"
    if t == "TIME":
        return "time without time zone"
    if t == "TEXT":
        return "text"
    if t == "BOOLEAN":
        return "boolean"
    if t in {"INTEGER", "INT"}:
        return "integer"
    if t == "BIGINT":
        return "bigint"
    if t == "SMALLINT":
        return "smallint"
    if t == "DOUBLE PRECISION":
        return "double precision"
    if t.startswith("NUMERIC"):
        m = re.match(r"NUMERIC\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)", t)
        if m:
            return f"numeric({m.group(1)},{m.group(2)})"
        return "numeric"
    if t.startswith("VARCHAR"):
        m = re.match(r"VARCHAR\s*\(\s*(\d+)\s*\)", t)
        if m:
            return f"character varying({m.group(1)})"
        return "character varying(255)"
    if t.startswith("CHAR"):
        m = re.match(r"CHAR\s*\(\s*(\d+)\s*\)", t)
        if m:
            return f"character({m.group(1)})"
        return "character(1)"
    return "text"


def load_datasource_field_types() -> dict[tuple[str, str], str]:
    cfg = load_db_cfg()
    conn = psycopg2.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        dbname=cfg["dbname"],
    )
    out: dict[tuple[str, str], str] = {}
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT lower(t.table_name) AS table_name,
                       lower(f.field_name) AS field_name,
                       f.data_type
                FROM datasource_tables t
                JOIN datasource_fields f ON f.table_id = t.table_id
                WHERE t.source_id = %s
                """,
                (SOURCE_ID,),
            )
            for table_name, field_name, data_type in cur.fetchall():
                out[(table_name, field_name)] = map_datasource_type_to_pg(data_type)
    finally:
        conn.close()
    return out


def load_ods_column_types() -> dict[tuple[str, str], str]:
    cfg = load_db_cfg()
    conn = psycopg2.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        dbname=cfg["dbname"],
    )
    pair_type: dict[tuple[str, str], str] = {}
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.relname AS table_name,
                       a.attname AS column_name,
                       pg_catalog.format_type(a.atttypid, a.atttypmod) AS column_type
                FROM pg_attribute a
                INNER JOIN pg_class c ON c.oid = a.attrelid
                INNER JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE a.attnum > 0
                  AND NOT a.attisdropped
                  AND c.relkind IN ('r', 'v', 'm', 'f', 'p')
                  AND c.relname LIKE 'ods_xmqsmzq_%'
                ORDER BY c.relname, a.attnum
                """
            )
            for table_name, column_name, column_type in cur.fetchall():
                pair_type[(table_name.lower(), column_name.lower())] = column_type.lower()
    finally:
        conn.close()
    return pair_type


def infer_type_fallback(col: str) -> str:
    if col == "etl_time":
        return "timestamp without time zone"
    if col.endswith("_count") or col in {
        "pingwei_beian_count",
        "contract_sign_days",
        "complaint_count",
        "objection_count",
    }:
        return "bigint"
    if (
        col.endswith("_date")
        or col.endswith("date")
        or col.endswith("_time")
        or col in {
            "operate_date",
            "kaibiao_date",
            "pingbiao_date",
            "tzs_operate_date",
            "winbid_date",
            "operatedate",
        }
    ):
        return "timestamp without time zone"
    if col.endswith("_guid") or col.endswith("guid") or col.endswith("_rowguid"):
        return "character varying(64)"
    if col.endswith("_code") or col.endswith("_no") or col.endswith("_num"):
        return "character varying(128)"
    if re.search(r"(?:^|_)(money|amount|price|total|assets|liability|profit|area|capital|income|cost|bond)(?:_|$)", col):
        return "numeric(20,4)"
    if any(
        token in col
        for token in [
            "name",
            "title",
            "address",
            "content",
            "reason",
            "remark",
            "desc",
            "members",
            "scope",
            "requirement",
        ]
    ):
        return "text"
    return "character varying(255)"


def extract_block(sql_text: str, marker: str, next_marker: str | None) -> str:
    start = sql_text.find(marker)
    if start < 0:
        return ""
    end = len(sql_text)
    if next_marker:
        idx = sql_text.find(next_marker, start + len(marker))
        if idx >= 0:
            end = idx
    return sql_text[start:end]


def extract_cte_source_map(block: str) -> dict[str, str]:
    cte_map: dict[str, str] = {}
    for m in re.finditer(
        r"([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(\s*[\s\S]*?\bFROM\s+([a-zA-Z0-9_\.]+)",
        block,
        re.IGNORECASE,
    ):
        cte_name = m.group(1).lower()
        src = m.group(2).split(".")[-1].strip('"').lower()
        if cte_name not in cte_map:
            cte_map[cte_name] = src
    return cte_map


def extract_alias_table_map(block: str, cte_map: dict[str, str]) -> dict[str, str]:
    alias_to_table: dict[str, str] = {}
    pattern = re.compile(
        r"\b(?:FROM|JOIN)\s+([a-zA-Z0-9_\.]+)\s+([a-zA-Z_][a-zA-Z0-9_]*)\b",
        re.IGNORECASE,
    )
    for table_name, alias in pattern.findall(block):
        pure = table_name.split(".")[-1].strip('"').lower()
        if pure in cte_map:
            pure = cte_map[pure]
        alias_to_table[alias.lower()] = pure
    return alias_to_table


def extract_select_items(block: str) -> list[SelectItem]:
    """解析 SELECT 列表，支持跨行的 CASE ... END AS alias。"""
    lines = block.splitlines()
    etl_idx = -1
    for i, line in enumerate(lines):
        if "CURRENT_TIMESTAMP AS etl_time" in line:
            etl_idx = i
            break
    if etl_idx < 0:
        return []

    select_idx = -1
    for i in range(etl_idx, -1, -1):
        if lines[i].strip() == "SELECT":
            select_idx = i
            break
    if select_idx < 0:
        return []

    items: list[SelectItem] = []
    seen: set[str] = set()
    buffer: list[str] = []
    item_end_re = re.compile(
        r"^(?P<expr>.+?)\s+AS\s+(?P<alias>[a-zA-Z_][a-zA-Z0-9_]*)\s*(?:/\*\s*(?P<comment>.*?)\s*\*/)?\s*,?\s*$",
        re.DOTALL | re.IGNORECASE,
    )

    for line in lines[select_idx + 1 : etl_idx + 1]:
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buffer.append(stripped.rstrip(","))
        combined = re.sub(r"\s+", " ", " ".join(buffer))
        m = item_end_re.match(combined)
        if not m:
            continue
        alias = m.group("alias")
        if alias in seen:
            buffer = []
            continue
        seen.add(alias)
        items.append(
            SelectItem(
                expression=re.sub(r"\s+", " ", m.group("expr").strip()),
                alias=alias,
                comment=(m.group("comment") or "").strip(),
            )
        )
        buffer = []
    return items


def _type_category(t: str) -> str:
    if t in {"smallint", "integer", "bigint"}:
        return "int"
    if t.startswith("numeric") or t in {"real", "double precision", "money"}:
        return "decimal"
    if t.startswith("character varying") or t.startswith("character(") or t in {"text", "citext"}:
        return "text"
    if t in {
        "date",
        "timestamp without time zone",
        "timestamp with time zone",
        "time without time zone",
        "time with time zone",
    }:
        return "time"
    if t in {"boolean"}:
        return "bool"
    return "other"


def resolve_common_type(types: set[str]) -> str:
    if not types:
        return "text"
    if len(types) == 1:
        return next(iter(types))

    categories = {_type_category(t) for t in types}
    if categories <= {"int"}:
        if "bigint" in types:
            return "bigint"
        if "integer" in types:
            return "integer"
        return "smallint"
    if categories <= {"int", "decimal"}:
        nums = [t for t in types if t.startswith("numeric")]
        if nums:
            return max(nums, key=lambda x: (len(x), x))
        return "numeric"
    if categories <= {"text"}:
        if "text" in types:
            return "text"
        lengths = []
        for t in types:
            m = re.match(r"character varying\((\d+)\)", t)
            if m:
                lengths.append(int(m.group(1)))
        if lengths:
            return f"character varying({max(lengths)})"
        return "text"
    if categories <= {"time"}:
        if "timestamp with time zone" in types:
            return "timestamp with time zone"
        if "timestamp without time zone" in types:
            return "timestamp without time zone"
        if types == {"date"}:
            return "date"
        return "timestamp without time zone"
    if categories == {"bool"}:
        return "boolean"
    return "text"


def resolve_cg_table(ods_table: str) -> str:
    if not ods_table:
        return ""
    if ods_table in ODS_TO_CG:
        return ODS_TO_CG[ods_table]
    if ods_table.startswith("ods_xmqsmzq_"):
        return ods_table.replace("ods_xmqsmzq_", "")
    return ods_table


def lookup_field_type(
    cg_table: str,
    col: str,
    ds_types: dict[tuple[str, str], str],
    ods_types: dict[tuple[str, str], str],
    ods_table: str,
) -> str | None:
    if cg_table and (cg_table, col) in ds_types:
        return ds_types[(cg_table, col)]
    if ods_table and (ods_table, col) in ods_types:
        return ods_types[(ods_table, col)]
    return None


def infer_type_from_expression(
    item: SelectItem,
    alias_table_map: dict[str, str],
    ds_types: dict[tuple[str, str], str],
    ods_types: dict[tuple[str, str], str],
) -> TypeInference:
    if item.alias == "etl_time":
        return TypeInference("timestamp without time zone", "expr")

    expr = item.expression
    upper = expr.upper()

    if "CURRENT_TIMESTAMP" in upper:
        return TypeInference("timestamp without time zone", "expr")
    if re.search(r"COUNT\s*\(", upper):
        return TypeInference("bigint", "expr")
    if "STRING_AGG" in upper:
        return TypeInference("text", "expr")
    if re.search(r"::\s*TEXT\b", expr, re.IGNORECASE):
        return TypeInference("text", "expr")
    if re.search(r"\bCASE\b", upper):
        case_refs = re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\b", expr)
        case_types: set[str] = set()
        for alias, col in case_refs:
            if alias.upper() in SQL_KEYWORDS:
                continue
            ods_table = alias_table_map.get(alias.lower(), "")
            cg_table = resolve_cg_table(ods_table)
            pg = lookup_field_type(cg_table, col.lower(), ds_types, ods_types, ods_table)
            if pg:
                case_types.add(pg)
        if case_types:
            merged = resolve_common_type(case_types)
            if _type_category(merged) == "decimal" or "/" in expr:
                return TypeInference(merged if merged.startswith("numeric") else "numeric(20,4)", "expr+datasource")
            return TypeInference(merged, "expr+datasource")
        if "/" in expr:
            return TypeInference("numeric(20,4)", "expr")

    refs = re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\b", expr)
    candidates: set[str] = set()
    sources: set[str] = set()
    for alias, col in refs:
        if alias.upper() in SQL_KEYWORDS:
            continue
        col_l = col.lower()
        alias_l = alias.lower()
        ods_table = alias_table_map.get(alias_l, "")
        if ods_table == "ods_xmqsmzq_code_field_mapping" and col_l == "code_name":
            candidates.add("text")
            sources.add("mapping")
            continue
        cg_table = resolve_cg_table(ods_table)
        pg = lookup_field_type(cg_table, col_l, ds_types, ods_types, ods_table)
        if pg:
            candidates.add(pg)
            sources.add("datasource" if (cg_table, col_l) in ds_types else "ods_pg")

    if candidates:
        return TypeInference(resolve_common_type(candidates), "+".join(sorted(sources)))

    return TypeInference(infer_type_fallback(item.alias), "fallback")


def _sql_quote(s: str) -> str:
    return s.replace("'", "''")


def fallback_column_comment(col: str) -> str:
    if col == "etl_time":
        return "ETL加载时间"
    if col.endswith("_rowguid"):
        base = col.removesuffix("_rowguid")
        return f"{base}行GUID"
    if col.endswith("rowguid"):
        return f"{col}行GUID"
    return col


def main() -> None:
    sql_text = RULE_SQL.read_text(encoding="utf-8")
    ds_types = load_datasource_field_types()
    ods_types = load_ods_column_types()

    ddl_parts = []
    audit_rows: list[str] = []

    ddl_parts.append("-- =============================================================================")
    ddl_parts.append("-- 项目全生命周期-招投中标模型 — DWD 物理模型 DDL")
    ddl_parts.append("-- 生成方式：scripts/generate_dwd_ddl_from_rules.py")
    ddl_parts.append("-- 类型来源：datasource_fields（DS-20260413-0C11638D）优先；加工规则解析源表.字段；")
    ddl_parts.append("--           ODS 已建表时回退 pg_catalog；仍无法解析时用列名启发式。")
    ddl_parts.append("-- 复核报告：output/AI_ASK/config/dwd_ddl_type_audit.md")
    ddl_parts.append("-- =============================================================================")
    ddl_parts.append("")

    for i, (marker, table_name) in enumerate(MARKERS):
        next_marker = MARKERS[i + 1][0] if i + 1 < len(MARKERS) else "-- 第三部分：质量校验 SQL"
        block = extract_block(sql_text, marker, next_marker)
        items = extract_select_items(block)
        if not items:
            continue

        cte_map = extract_cte_source_map(block)
        alias_table_map = extract_alias_table_map(block, cte_map)

        ddl_parts.append(f"-- {table_name}")
        ddl_parts.append(f"DROP TABLE IF EXISTS {table_name};")
        ddl_parts.append(f"CREATE TABLE IF NOT EXISTS {table_name} (")
        lines = []
        col_comments: list[tuple[str, str]] = []
        for item in items:
            inferred = infer_type_from_expression(item, alias_table_map, ds_types, ods_types)
            lines.append(f"    {item.alias} {inferred.pg_type}")
            col_comments.append((item.alias, item.comment or fallback_column_comment(item.alias)))
            audit_rows.append(
                f"| {table_name} | {item.alias} | `{item.expression[:60]}` | {inferred.pg_type} | {inferred.source} |"
            )
        ddl_parts.append(",\n".join(lines))
        ddl_parts.append(");")
        table_comment = TABLE_COMMENTS.get(table_name, table_name)
        ddl_parts.append(f"COMMENT ON TABLE {table_name} IS '{_sql_quote(table_comment)}';")
        for col_name, comment in col_comments:
            ddl_parts.append(
                f"COMMENT ON COLUMN {table_name}.{col_name} IS '{_sql_quote(comment)}';"
            )
        pk = PK_HINTS.get(table_name)
        if pk:
            ddl_parts.append(f"-- 建议主键/唯一键：({pk})")
        ddl_parts.append("")

    OUT_DDL.write_text("\n".join(ddl_parts) + "\n", encoding="utf-8")

    audit_md = [
        "# DWD DDL 字段类型复核",
        "",
        "依据 `datasource_fields.data_type`（源库 GGJY）与加工规则中的 `别名.字段` 解析。",
        "",
        "| DWD表 | 列名 | 表达式(截断) | DDL类型 | 推断来源 |",
        "|-------|------|--------------|---------|----------|",
        *audit_rows,
    ]
    TYPE_AUDIT_MD.parent.mkdir(parents=True, exist_ok=True)
    TYPE_AUDIT_MD.write_text("\n".join(audit_md) + "\n", encoding="utf-8")

    print(str(OUT_DDL))
    print(str(TYPE_AUDIT_MD))


if __name__ == "__main__":
    main()
