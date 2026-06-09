#!/usr/bin/env python3
"""Audit DWD processing SQL column refs against datasource_fields metadata."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor

ROOT = Path(__file__).resolve().parents[1]
RULE_SQL = ROOT / "output" / "AI_ASK" / "项目全生命周期-招投中标模型-加工规则.sql"
OUT_JSON = ROOT / "output" / "AI_ASK" / "config" / "dwd_field_metadata_audit.json"
OUT_MD = ROOT / "output" / "AI_ASK" / "config" / "dwd_field_metadata_audit.md"

SOURCE_ID = "DS-20260413-0C11638D"

DWD_MARKERS = [
    ("DWD-1：dwd_xmqsmzq_xmbdjbxxb", "dwd_xmqsmzq_xmbdjbxxb", True),
    ("DWD-2：dwd_xmqsmzq_zbggwjxxkb", "dwd_xmqsmzq_zbggwjxxkb", False),
    ("DWD-3：dwd_xmqsmzq_tbxxkb", "dwd_xmqsmzq_tbxxkb", False),
    ("DWD-4：dwd_xmqsmzq_kpbjgxxkb", "dwd_xmqsmzq_kpbjgxxkb", False),
    ("DWD-5：dwd_xmqsmzq_zbgsmxkb", "dwd_xmqsmzq_zbgsmxkb", True),
    ("DWD-6：dwd_xmqsmzq_zbtzsjgkb", "dwd_xmqsmzq_zbtzsjgkb", False),
]

# ODS table -> CG metadata table name
ODS_TO_CG = {
    "ods_xmqsmzq_cg_biaoduaninfo": "cg_biaoduaninfo",
    "ods_xmqsmzq_cg_projectinfo": "cg_projectinfo",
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
}

KEY_FIELD_HINTS = {
    "cg_biaoduaninfo": {
        "biaoduanguid", "projectguid", "fabaoguid", "biaoduanno", "biaoduanname",
        "projectno", "projectname", "zhaobiaofangshi", "zhaobiaotype", "kaibiaodate",
        "zhongbiaodanweiguid", "zhongbiaodanweiname", "statuscode",
    },
    "cg_projectinfo": {"projectguid", "projectno", "projectname", "investprojectcode"},
    "cg_toubiaodanwei": {
        "biaoduanguid", "danweiguid", "danweiname", "toubiaoprice", "iszhongbiao",
    },
    "cg_kaipingbiaoresult": {
        "biaoduanguid", "projectguid", "projectno", "kaibiaodate", "pingbiaodate",
        "frirstdanweiguid", "frirsdanweiname", "seconddanweiguid", "thirddanweiguid",
    },
    "cg_zhongbiaodetail": {
        "biaoduanguid", "danweiguid", "danweiname", "zhongbiaomoney", "zhongbiaoprice",
    },
    "cg_zhongbiaotzs": {"biaoduanguid", "danweiguid", "tongzhishuno", "zhongbiaoprice"},
    "cg_zhaobiaogginfo": {"gonggaoguid", "gonggaono", "projectno", "kaibiaodate"},
}


def load_env() -> dict:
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
    """Map CTE name -> underlying ods_xmqsmzq_* table (first FROM in CTE body)."""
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


def extract_select_refs(block: str) -> list[dict]:
    lines = block.splitlines()
    etl_idx = next(
        (i for i, line in enumerate(lines) if "CURRENT_TIMESTAMP AS etl_time" in line), -1
    )
    if etl_idx < 0:
        return []
    select_idx = next(
        (i for i in range(etl_idx, -1, -1) if lines[i].strip() == "SELECT"), -1
    )
    if select_idx < 0:
        return []

    refs = []
    row_re = re.compile(
        r"^\s*(?P<expr>.+?)\s+AS\s+(?P<alias>[a-zA-Z_][a-zA-Z0-9_]*)\s*(?:/\*.*?\*/)?\s*,?\s*$"
    )
    for line in lines[select_idx + 1 : etl_idx + 1]:
        m = row_re.match(line.strip())
        if not m:
            continue
        expr = m.group("expr").strip()
        dwd_alias = m.group("alias")
        for alias, col in re.findall(
            r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\b", expr
        ):
            if alias.upper() in {"SELECT", "FROM", "WHERE", "AND", "OR", "CASE", "WHEN", "THEN", "ELSE", "END", "NULLIF", "TRIM", "COALESCE", "STRING_AGG", "COUNT", "MAX", "CURRENT_TIMESTAMP"}:
                continue
            refs.append(
                {
                    "dwd_alias": dwd_alias,
                    "expr": expr,
                    "src_alias": alias.lower(),
                    "src_col": col.lower(),
                }
            )
    return refs


def load_metadata(conn, table_names: list[str]) -> dict[str, set[str]]:
    names_upper = [t.upper() for t in table_names]
    sql = """
        SELECT lower(t.table_name) AS table_name, lower(f.field_name) AS field_name
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        WHERE t.source_id = %s AND upper(t.table_name) = ANY(%s)
    """
    meta: dict[str, set[str]] = defaultdict(set)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, (SOURCE_ID, names_upper))
        for row in cur.fetchall():
            meta[row["table_name"]].add(row["field_name"])
    return meta


def main() -> None:
    sql_text = RULE_SQL.read_text(encoding="utf-8")
    cfg = load_env()
    conn = psycopg2.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        dbname=cfg["dbname"],
    )

    cg_tables = sorted(set(ODS_TO_CG.values()))
    meta = load_metadata(conn, cg_tables)
    conn.close()

    report = {"invalid": [], "valid_by_dwd": {}, "missing_key": []}

    for i, (marker, dwd_table, skip_missing_key) in enumerate(DWD_MARKERS):
        next_marker = DWD_MARKERS[i + 1][0] if i + 1 < len(DWD_MARKERS) else "-- 第三部分"
        block = extract_block(sql_text, marker, next_marker)
        cte_map = extract_cte_source_map(block)
        alias_map = extract_alias_table_map(block, cte_map)
        refs = extract_select_refs(block)
        used_src_cols: dict[str, set[str]] = defaultdict(set)
        invalid = []

        computed_cols = {
            "chengqing_count",
            "last_chengqing_date",
            "consortium_members",
            "pingwei_beian_count",
            "iszhongbiao",
        }

        for r in refs:
            if r["src_col"] in computed_cols:
                continue
            ods_table = alias_map.get(r["src_alias"], "")
            cg_table = ODS_TO_CG.get(ods_table, ods_table.replace("ods_xmqsmzq_", ""))
            if not cg_table or cg_table not in meta:
                continue
            used_src_cols[cg_table].add(r["src_col"])
            if r["src_col"] not in meta[cg_table]:
                invalid.append(
                    {
                        "dwd_table": dwd_table,
                        "dwd_alias": r["dwd_alias"],
                        "expr": r["expr"],
                        "src_table": cg_table,
                        "src_col": r["src_col"],
                    }
                )

        report["valid_by_dwd"][dwd_table] = {
            "invalid_count": len(invalid),
            "invalid": invalid,
        }
        report["invalid"].extend(invalid)

        if skip_missing_key:
            continue
        for cg_table, hints in KEY_FIELD_HINTS.items():
            if cg_table not in used_src_cols and cg_table not in {ODS_TO_CG.get(v, "") for v in alias_map.values()}:
                continue
            present = meta.get(cg_table, set())
            for hint in hints:
                if hint in present and hint not in used_src_cols.get(cg_table, set()):
                    # only suggest if table is actually joined in this block
                    if cg_table in {ODS_TO_CG.get(alias_map.get(a, ""), "") for a in alias_map} or any(
                        ODS_TO_CG.get(t, "") == cg_table for t in alias_map.values()
                    ):
                        report["missing_key"].append(
                            {
                                "dwd_table": dwd_table,
                                "src_table": cg_table,
                                "field_name": hint,
                            }
                        )

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# DWD 字段元数据审计",
        "",
        f"无效字段引用共 **{len(report['invalid'])}** 处。",
        "",
        "## 无效引用（需删除或改字段名）",
        "",
    ]
    by_dwd: dict[str, list] = defaultdict(list)
    for item in report["invalid"]:
        by_dwd[item["dwd_table"]].append(item)
    for dwd, items in by_dwd.items():
        lines.append(f"### {dwd}")
        lines.append("")
        lines.append("| DWD列 | 源表 | 源字段 | 表达式 |")
        lines.append("|-------|------|--------|--------|")
        for it in items:
            lines.append(
                f"| {it['dwd_alias']} | {it['src_table']} | {it['src_col']} | `{it['expr'][:80]}` |"
            )
        lines.append("")

    if report["missing_key"]:
        lines.append("## 建议补充的关键字段（参考表除外）")
        lines.append("")
        for it in report["missing_key"]:
            lines.append(f"- {it['dwd_table']}: `{it['src_table']}.{it['field_name']}`")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(OUT_JSON)
    print(OUT_MD)
    print(f"invalid={len(report['invalid'])}")


if __name__ == "__main__":
    main()
