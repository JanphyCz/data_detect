# -*- coding: utf-8 -*-
"""List dispatch-related tables for DS-20260403-B4160994 from probe DB."""
import sys
from pathlib import Path

import psycopg2
import psycopg2.extras

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _paths import PROJECT_ROOT  # noqa: E402

SID = "DS-20260403-B4160994"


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


def main():
    conn = psycopg2.connect(**load_db())
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute(
        """
        SELECT table_name, table_name_cn, row_count, schema_name
        FROM datasource_tables
        WHERE source_id = %s
          AND (
            upper(table_name) LIKE '%%DISPATCH%%'
            OR table_name_cn LIKE '%%调度%%'
            OR (upper(table_name) LIKE '%%POINT%%' AND table_name_cn LIKE '%%重点%%')
            OR upper(table_name) LIKE '%%MAJOR_PLAN%%'
          )
        ORDER BY table_name
        """,
        (SID,),
    )
    rows = [dict(r) for r in cur.fetchall()]
    print("DISPATCH_RELATED_TABLES", len(rows))
    for r in rows:
        cn = r["table_name_cn"] or "-"
        print(f"  {r['table_name']}\t{cn}\t{r['row_count']}")

    key_tables = [
        "COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR",
        "COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE",
        "COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT",
        "COM_PROJECT_DISPATCH_IMPL_MAJOR",
        "COM_PROJECT_DISPATCH_IMPL_LARGE",
        "COM_PROJECT_DISPATCH_IMPL_POINT",
        "COM_DISPATCH_TASK_ISSUED",
        "COM_POINT_PLAN_TASK_PROJECT",
        "COM_MAJOR_PLAN_TASK_PROJECT",
    ]
    for tn in key_tables:
        cur.execute(
            """
            SELECT f.field_name, f.field_name_cn,
                   q.uniqueness_rate, q.unique_count, q.duplicate_count, q.total_count,
                   c.result_sub_type, c.distinct_count
            FROM datasource_tables t
            JOIN datasource_fields f ON f.table_id = t.table_id
            LEFT JOIN LATERAL (
              SELECT uniqueness_rate, unique_count, duplicate_count, total_count
              FROM data_quality_results dq WHERE dq.field_id = f.field_id
              ORDER BY check_time DESC NULLS LAST LIMIT 1
            ) q ON true
            LEFT JOIN LATERAL (
              SELECT result_sub_type, distinct_count
              FROM code_field_probe_results cr
              WHERE upper(cr.table_name)=upper(t.table_name)
                AND upper(cr.field_name)=upper(f.field_name)
              ORDER BY probed_at DESC NULLS LAST LIMIT 1
            ) c ON true
            WHERE t.source_id=%s AND upper(t.table_name)=upper(%s)
              AND upper(f.field_name) IN (
                'TASK_NUMBER','PROJECT_ID','ID','SOURCE_ID','SOURCE_PROJECT_ID',
                'DISPATCH_DATE','START_TIME','END_TIME'
              )
            ORDER BY f.field_name
            """,
            (SID, tn),
        )
        fr = [dict(r) for r in cur.fetchall()]
        if not fr:
            print(f"\n{tn}: NOT FOUND")
            continue
        print(f"\n{tn}:")
        for f in fr:
            print(
                f"  {f['field_name']:22} {f['field_name_cn'] or ''} "
                f"uniq={f['uniqueness_rate']} dup={f['duplicate_count']} "
                f"total={f['total_count']} sub={f['result_sub_type']}"
            )

    # sample TASK_NUMBER from quality results for POINT table
    cur.execute(
        """
        SELECT dq.sample_data
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        JOIN data_quality_results dq ON dq.field_id = f.field_id
        WHERE t.source_id=%s AND upper(t.table_name)='COM_PROJECT_DISPATCH_IMPL_POINT'
          AND upper(f.field_name)='TASK_NUMBER'
        ORDER BY dq.check_time DESC NULLS LAST
        LIMIT 1
        """,
        (SID,),
    )
    samp = cur.fetchone()
    if samp and samp.get("sample_data"):
        print("\nPOINT TASK_NUMBER samples:", samp["sample_data"][:500])

    conn.close()


if __name__ == "__main__":
    main()
