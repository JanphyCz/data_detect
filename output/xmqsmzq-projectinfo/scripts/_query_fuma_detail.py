# -*- coding: utf-8 -*-
"""Detailed 项目统一赋码 table analysis for DS-20260403-B4160994."""
import json
from pathlib import Path

import psycopg2
import psycopg2.extras

ROOT = Path(__file__).resolve().parents[3]
SID = "DS-20260403-B4160994"
OUT = Path(__file__).resolve().parents[1] / "data" / "fuma_tables_detail.json"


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

    # A. 表中文名/表名直接含「赋码」
    cur.execute(
        """
        SELECT table_name, table_name_cn, row_count
        FROM datasource_tables
        WHERE source_id = %s
          AND (
            table_name_cn ILIKE '%%赋码%%'
            OR upper(table_name) LIKE '%%DC_PROJECT%%'
            OR upper(table_name) LIKE '%%DC\\_%%' ESCAPE '\\'
          )
        ORDER BY row_count DESC NULLS LAST, table_name
        """,
        (SID,),
    )
    direct_fuma = [dict(r) for r in cur.fetchall()]

    # B. 储备/项目基本信息核心表
    core_names = [
        "DC_PROJECT",
        "COM_PROJECT_INFO",
        "PROJECT_RECORD_INFO",
        "PROJECT_RECORD_INFO_DETAIL",
        "PROJECT_LEREP_INFO",
        "REGION_APPLY_PROJECT_INFO",
        "DC_PROJECT_STATISTIC",
        "LARGE_PROJECT",
        "PROJECT_GEOGRAPHY_POSITION",
        "ATTACHMENT",
    ]
    cur.execute(
        """
        SELECT table_name, table_name_cn, row_count
        FROM datasource_tables
        WHERE source_id = %s AND upper(table_name) = ANY(%s)
        ORDER BY table_name
        """,
        (SID, [n.upper() for n in core_names]),
    )
    core_tables = [dict(r) for r in cur.fetchall()]

    # C. 字段级：赋码/项目代码/SEQ_ID 命中表（排除明显调度历史表噪音）
    cur.execute(
        """
        SELECT t.table_name, t.table_name_cn, t.row_count,
               json_agg(json_build_object(
                 'field_name', f.field_name,
                 'field_name_cn', f.field_name_cn,
                 'description', f.description
               ) ORDER BY f.field_name) AS match_fields
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        WHERE t.source_id = %s
          AND (
            f.field_name_cn ILIKE ANY(ARRAY['%%赋码%%','%%项目代码%%','%%统一代码%%'])
            OR upper(f.field_name) IN ('SEQ_ID','PROJECT_CODE','DC_PROJECT_ID','SOURCE_PROJECT_ID')
            OR f.description ILIKE ANY(ARRAY['%%赋码%%','%%项目代码%%'])
          )
          AND NOT (
            upper(t.table_name) LIKE '%%DISPATCH%%HISTORY%%'
            OR upper(t.table_name) LIKE 'V\\_%%' ESCAPE '\\'
            OR upper(t.table_name) LIKE 'TMP\\_%%' ESCAPE '\\'
          )
        GROUP BY t.table_name, t.table_name_cn, t.row_count
        ORDER BY t.row_count DESC NULLS LAST, t.table_name
        """,
        (SID,),
    )
    field_hits = [dict(r) for r in cur.fetchall()]

    # D. DC_PROJECT 全字段摘要
    cur.execute(
        """
        SELECT f.field_name, f.field_name_cn, f.description, f.data_type,
               q.total_count, q.completeness_rate, q.uniqueness_rate,
               dq.sample_data
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        LEFT JOIN LATERAL (
          SELECT total_count, completeness_rate, uniqueness_rate, sample_data
          FROM data_quality_results dq
          WHERE dq.field_id = f.field_id
          ORDER BY check_time DESC NULLS LAST LIMIT 1
        ) q ON true
        LEFT JOIN LATERAL (
          SELECT sample_data FROM data_quality_results dq
          WHERE dq.field_id = f.field_id
          ORDER BY check_time DESC NULLS LAST LIMIT 1
        ) dq ON true
        WHERE t.source_id = %s AND upper(t.table_name) = 'DC_PROJECT'
        ORDER BY f.field_name
        """,
        (SID,),
    )
    dc_fields = [dict(r) for r in cur.fetchall()]

    # E. COM_PROJECT_INFO 全字段摘要
    cur.execute(
        """
        SELECT f.field_name, f.field_name_cn, f.description, f.data_type,
               q.total_count, q.completeness_rate, q.uniqueness_rate
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        LEFT JOIN LATERAL (
          SELECT total_count, completeness_rate, uniqueness_rate
          FROM data_quality_results dq
          WHERE dq.field_id = f.field_id
          ORDER BY check_time DESC NULLS LAST LIMIT 1
        ) q ON true
        WHERE t.source_id = %s AND upper(t.table_name) = 'COM_PROJECT_INFO'
        ORDER BY f.field_name
        """,
        (SID,),
    )
    reserve_fields = [dict(r) for r in cur.fetchall()]

    # F. PROJECT_RECORD_INFO 赋码相关字段
    cur.execute(
        """
        SELECT f.field_name, f.field_name_cn, f.description, f.data_type,
               q.total_count, q.completeness_rate, q.uniqueness_rate
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        LEFT JOIN LATERAL (
          SELECT total_count, completeness_rate, uniqueness_rate
          FROM data_quality_results dq
          WHERE dq.field_id = f.field_id
          ORDER BY check_time DESC NULLS LAST LIMIT 1
        ) q ON true
        WHERE t.source_id = %s AND upper(t.table_name) = 'PROJECT_RECORD_INFO'
          AND (
            f.field_name_cn ILIKE ANY(ARRAY['%%赋码%%','%%项目%%','%%代码%%','%%法人%%','%%单位%%','%%投资%%','%%名称%%'])
            OR upper(f.field_name) IN ('PROJECT_CODE','SEQ_ID','PROJECT_NAME')
          )
        ORDER BY f.field_name
        """,
        (SID,),
    )
    record_fields = [dict(r) for r in cur.fetchall()]

    conn.close()

    out = {
        "source_id": SID,
        "source_name": "发改-重大项目调度管理系统库",
        "direct_fuma_tables": direct_fuma,
        "core_tables": core_tables,
        "field_hits_ex_dispatch_history": field_hits,
        "dc_project_fields": dc_fields,
        "com_project_info_fields": reserve_fields,
        "project_record_info_key_fields": record_fields,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("direct_fuma", len(direct_fuma))
    for r in direct_fuma:
        print(f"  {r['table_name']}\t{r['table_name_cn']}\t{r['row_count']}")
    print("core_tables", len(core_tables))
    for r in core_tables:
        print(f"  {r['table_name']}\t{r['table_name_cn']}\t{r['row_count']}")
    print("field_hits", len(field_hits))
    print("dc_fields", len(dc_fields))
    print("written", OUT)


if __name__ == "__main__":
    main()
