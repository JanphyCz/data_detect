# -*- coding: utf-8 -*-
"""Query probe DB for 项目统一赋码 related tables in DS-20260403-B4160994."""
import json
import sys
from pathlib import Path

import psycopg2
import psycopg2.extras

ROOT = Path(__file__).resolve().parents[3]
SID = "DS-20260403-B4160994"


def load_db():
    cfg = dict(host="127.0.0.1", port=5432, dbname="data_detect", user="postgres", password="postgres")
    env = ROOT / ".env"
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


def main():
    conn = psycopg2.connect(**load_db())
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    out = {"source_id": SID, "tables_by_name": [], "tables_by_field": [], "table_level_hits": []}

    cur.execute(
        """
        SELECT table_name, table_name_cn, row_count, schema_name
        FROM datasource_tables
        WHERE source_id = %s
          AND (
            table_name_cn ILIKE ANY(ARRAY['%%赋码%%','%%统一码%%','%%项目代码%%','%%项目信息%%','%%储备%%','%%立项%%','%%备案%%'])
            OR upper(table_name) LIKE '%%DC_%%'
            OR upper(table_name) LIKE '%%PROJECT%%INFO%%'
            OR upper(table_name) LIKE '%%PROJECT_RECORD%%'
            OR upper(table_name) LIKE '%%COM_PROJECT%%'
          )
        ORDER BY table_name
        """,
        (SID,),
    )
    out["tables_by_name"] = [dict(r) for r in cur.fetchall()]

    cur.execute(
        """
        SELECT t.table_name, t.table_name_cn, t.row_count,
               json_agg(json_build_object(
                 'field_name', f.field_name,
                 'field_name_cn', f.field_name_cn,
                 'description', f.description,
                 'data_type', f.data_type
               ) ORDER BY f.field_name) AS match_fields
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        WHERE t.source_id = %s
          AND (
            f.field_name_cn ILIKE ANY(ARRAY['%%赋码%%','%%项目代码%%','%%统一代码%%','%%统一赋码%%','%%储备%%'])
            OR upper(f.field_name) IN (
              'SEQ_ID','PROJECT_CODE','DC_PROJECT_ID','SOURCE_PROJECT_ID',
              'INVEST_PROJECT_CODE','UNIFIED_CODE','APPROVAL_PROJECT_CODE'
            )
            OR f.description ILIKE ANY(ARRAY['%%赋码%%','%%项目代码%%','%%统一赋码%%','%%储备项目%%'])
          )
        GROUP BY t.table_name, t.table_name_cn, t.row_count
        ORDER BY t.table_name
        """,
        (SID,),
    )
    out["tables_by_field"] = [dict(r) for r in cur.fetchall()]

    cur.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema='public' AND table_name='table_level_probe_results'
        ORDER BY ordinal_position
        """
    )
    tlp_cols = [r["column_name"] for r in cur.fetchall()]
    out["table_level_probe_columns"] = tlp_cols

    if "analysis_report" in tlp_cols:
        cur.execute(
            """
            SELECT table_name, table_name_cn, row_count, analysis_report
            FROM table_level_probe_results
            WHERE source_id = %s
              AND (
                analysis_report ILIKE '%%赋码%%'
                OR analysis_report ILIKE '%%项目统一%%'
                OR analysis_report ILIKE '%%项目代码%%'
                OR table_name ILIKE '%%DC_PROJECT%%'
                OR table_name ILIKE '%%PROJECT_INFO%%'
                OR table_name ILIKE '%%PROJECT_RECORD%%'
              )
            ORDER BY table_name
            """,
            (SID,),
        )
        for r in cur.fetchall():
            row = dict(r)
            if row.get("analysis_report") and isinstance(row["analysis_report"], str):
                try:
                    row["analysis_report"] = json.loads(row["analysis_report"])
                except json.JSONDecodeError:
                    pass
            out["table_level_hits"].append(row)

    # theme tags if any
    for tag_table in ("table_theme_tags", "datasource_table_tags", "business_theme_tables"):
        cur.execute(
            """
            SELECT 1 FROM information_schema.tables
            WHERE table_schema='public' AND table_name=%s
            """,
            (tag_table,),
        )
        if cur.fetchone():
            out[f"has_{tag_table}"] = True

    conn.close()

    out_path = Path(__file__).resolve().parent.parent / "data" / "fuma_tables_probe.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    print("tables_by_name", len(out["tables_by_name"]))
    for r in out["tables_by_name"]:
        print(f"  {r['table_name']}\t{r.get('table_name_cn') or '-'}\t{r.get('row_count')}")
    print("tables_by_field", len(out["tables_by_field"]))
    for r in out["tables_by_field"]:
        print(f"  {r['table_name']}\t{r.get('table_name_cn') or '-'}\t{r.get('row_count')}")
    print("table_level_hits", len(out["table_level_hits"]))
    print("written", out_path)


if __name__ == "__main__":
    main()
